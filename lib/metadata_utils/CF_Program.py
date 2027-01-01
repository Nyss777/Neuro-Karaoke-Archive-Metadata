import json
import logging
import bisect
import os
import re
import unicodedata
from pathlib import Path
from typing import cast

import hjson
import xxhash
from mutagen.id3 import (
    APIC,
    COMM,
    ID3,
    SYLT,
    TALB,
    TDRC,
    TIT2,
    TPE1,
    TPE2,
    TPOS,
    TRCK,
    USLT,
    Encoding,
    ID3NoHeaderError,
)
from tinytag import TinyTag, UnsupportedFormatError

from .embed_lyrics import (
    contains_cjk,
    convert_lyric_complex,
    convert_lyric_simple,
    get_embedded_lyrics,
)

logger = logging.getLogger(__name__)

SCRIPT_FOLDER = Path(__file__).parent.parent.parent

try:
    with open(SCRIPT_FOLDER / "config.json") as f:
        CONFIGS = json.load(f)

except Exception:
    logger.exception("Failed to load album cover config")
    ALBUMS_COVER_PATH = None

else:
    ALBUMS_COVER_PATH = Path(CONFIGS["ALBUMS_COVER_PATH"])


ALBUM_COVERS = {
    "1": 'Disc 1 cover art by paccha.jpg',
    "2": 'Disc 2 cover art by kapxapius.jpg',
    "3": 'Disc 3 cover art by paccha.jpg',
    "4": 'Disc 4 cover art by ppchan.jpg',
    "5": 'Disc 5 cover art by paccha.jpg',
    "6": 'Disc 6 cover art by koilccc.jpg',
    "7": 'Disc 7 cover art by nostyx.jpg',
    "8": 'Disc 8 cover art by lukuwo.jpg',
    "9": 'Disc 9 cover art by lingyouzzz.jpg',
    # "66": 'Disc 66 cover art by tanhuluu.jpg',
    "天天天国地獄国": 'Tententengoku Jigokukoku cover art by copper1ion.jpg',
}

DISC_NAMES = {
    "1": 'Humble Beginnings',
    "2": 'A Small Upgrade',
    "3": 'The Gold Standard',
    "4": 'First Anniversary',
    "5": 'Non-Stop Innovation',
    "6": 'Second Anniversary',
    "7": 'Background Running Process',
    "8": 'Third Anniversary',
    "9": 'Regularly Scheduled Program'
}


class Song:


    FIELDS = (
            "Date",
            "Title",
            "TitleOG",
            "Identify",
            "Artist",
            "ArtistOG",
            "CoverArtist",
            "Version",
            "GlobalTrack",
            "Comment",
            "Special",
            "xxHash"
            )

    ALBUM_INITIAL_INDEX_MAPPING : dict[str, int] = {}

    ALBUM_TOTALS : dict[str, int] = {}

    ALBUM_UPPER_LIMITS : dict[str, str] = {}

    def __init__(self, path: Path | str, allow_incompatible : bool = False, allow_fake_path: bool = False):
        self.path = Path(path)
        self.Date: str = ''
        self.Title: str = '' # Promise of English
        self.TitleOG: str = '' # Not english
        self.Identify: str = ''
        self.Artist: str = ''
        self.ArtistOG: str = ''
        self.CoverArtist: str = ''
        self.Version: str = ''
        self.GlobalTrack: int = 0
        self.Comment: str = ''
        self.Special: str = ''
        self.xxHash: str = ''

        if not allow_fake_path and (not self.path.exists() or self.path.is_dir()):
            raise ValueError("The specified path is invalid!",
                            f"Invalid path: {self.path}")

        if not allow_incompatible and self.path.suffix != ".mp3":
            raise ValueError("Incompatible format, only compatible with mp3s!",
                            f"Invalid path: {self.path}")

        self.load()

    def __repr__(self) -> str:
        return self.filename

    def __eq__(self, other: object, /) -> bool:
        if not isinstance(other, Song):
            return False
        return self.filename + self.xxHash == other.filename + other.xxHash

    def __hash__(self) -> int:
        return hash(self.filename + self.xxHash)

    @property
    def filename(self) -> str:

        if not (self.Artist and self.Title):
            return self.path.name

        filename = f"{self.Track_Number}. {self.Artist} - {self.Title} "
        if self.Identify:
            filename += f"({self.Identify}) "


        if '&' not in self.CoverArtist:
            filename += f"({self.CoverArtist}.v{self.Version})"

        elif self.CoverArtist.count('&') == 2:
            filename += f"(Trio.v{self.Version}) ({self.CoverArtist})"

        else:
            filename += f"(Duet.v{self.Version}) ({self.CoverArtist})"

        filename = sanitize_filename(filename)
        filename += '.mp3'

        return filename

    @property
    def Track(self) -> str:
        '''
        Local album representation the GlobalTrack
        '''
        offset = Song.ALBUM_INITIAL_INDEX_MAPPING.get(self.Discnumber)
        if offset is None:
            raise RuntimeError("ALBUM_INITIAL_INDEX_MAPPING must be initialized with initialize_album_context()")

        return str(self.GlobalTrack - offset + 1)


    @property
    def Discnumber(self) -> str:
        if not Song.ALBUM_UPPER_LIMITS:
            raise RuntimeError("ALBUM_UPPER_LIMITS must be initialized with initialize_disc_mapping")

        if self.GlobalTrack <= 148:
            return self._get_natural_disc()
        else:
            return self._get_artificial_disc()

    def _get_artificial_disc(self) -> str:
        disc_mapping = Song.ALBUM_UPPER_LIMITS.copy()
        del disc_mapping["2"] # remove disc 2 since there is a date overlap between disc 2 and 3

        keys = list(disc_mapping.keys())
        bounds = list(disc_mapping.values())
        i = bisect.bisect_left(bounds, self.Date)  # first upper bound >= date

        if i < len(keys):
            return keys[i]
        else:
            return str(int(keys[-1]) + 1 ) # last disc + 1

    def _get_natural_disc(self) -> str:
        if self.Date <= Song.ALBUM_UPPER_LIMITS["1"]:
            return "1"
        else:
            return "2"

    @property
    def TIT2(self) -> str:

        if self.TitleOG:
            TIT2 = f"{self.TitleOG} ({self.Title})"
        else:
            TIT2 = self.Title

        if self.Identify:
            TIT2 += f" - {self.Identify}"

        return TIT2

    @property
    def TPE1(self) -> str:

        artist = f"{self.ArtistOG} ({self.Artist})" if self.ArtistOG else self.Artist

        if '&' not in self.CoverArtist:
            return  f"{self.CoverArtist} - {artist}"

        elif self.CoverArtist.count('&') == 2:
            return f"Trio ({self.CoverArtist}) - {artist}"

        else:
            return f"Duet ({self.CoverArtist}) - {artist}"

    @property
    def TALB(self) -> str:
        return f"{DISC_NAMES.get(self.Discnumber, "INVALID ALBUM NUMBER").upper()}: Neuro-Sama Karaoke Vol. {self.Discnumber}"

    @property
    def TDRC(self) -> str:
        return self.COMM_ENG[:4]

    @property
    def COMM_ENG(self) -> str:
        if not self.Comment:
            self.Comment = "None"

        if self.Comment != "None":
            return f"{self.Date} //{self.Comment}"
        else:
            return self.Date

    @property
    def Track_Number(self) -> str:

        """Local Track number with 3-digit padding"""

        return self.Track.zfill(3)

    @property
    def TRCK(self) -> str|None:
        album_total = Song.ALBUM_TOTALS.get(self.Discnumber)
        if album_total is None:
            raise RuntimeError(f"ALBUM_TOTALS must be initialized initialize_album_context()")

        if self.Discnumber == Song.latest_album():
            return f"{self.Track}"

        return f"{self.Track}/{album_total}"

    def load(self) -> None:
        if self.path.suffix == ".hjson":
            self.load_hjson(self.path)
            return

        payload = self._get_raw_json()
        if not payload:
            return

        data = json.loads(payload)
        self.load_dict(data)

    def save(self) -> None:
        self.set_tags()
        self.rename()

    def load_hjson(self, hjson_path: Path):
        try:
            with open(hjson_path, encoding="utf-8") as f:
                content = f.read()
            metadata = cast(dict[str, str|int|float], hjson.loads(content))
            self.load_hjson_payload(metadata)

        except Exception:
            logger.exception(f"Unable to process metadata for {hjson_path}.")

    def load_hjson_payload(self, hjson_data: dict[str, (str | int | float)]) -> None:

        data = {
        field: str(hjson_data.get(field)) for field in Song.FIELDS
        }

        self.load_dict(data)

    def load_dict(self, d: dict[str, str]):

        for field in Song.FIELDS:
            if field in d:
                if field == "GlobalTrack":
                    setattr(self, field, int(d[field]))
                    continue

                if d[field] == "None":
                    setattr(self, field, "") # removes bad fields
                    continue

                setattr(self, field, d[field])

        if self.Special == "":
            self.Special = "0"

    def get_raw(self, key: str) -> str:

        json = self._get_raw_json()

        pattern = f"\"{key}\":\"(.*?)\""

        match = re.search(pattern, json)

        if match is None:
            return ""
        else:
            return match.group(1)

    def _get_raw_json(self) -> str:

        """Return raw JSON string or an empty string."""

        try:
            tags = TinyTag.get(self.path, tags=True, image=False)

        except UnsupportedFormatError:
            return ""

        except FileNotFoundError:
            return ""

        texts = tags.other.get("comment") or []
        if tags.comment:
            texts.append(tags.comment)

        if not texts:
            logger.debug("No comments found in tags.")
            return ""

        for text in texts:
            if text.startswith('{"Date":'):
                return text

        return ""

    def _get_raw_element(self, json: str, key: str) -> str:

        pattern = f"\"{key}\":\"(.*?)\""

        match = re.search(pattern, json)

        if match is None:
            return ""
        else:
            return match.group(1)

    @staticmethod
    def latest_album() -> str:
        latest = '1'
        for i in range(1, 66):
            if DISC_NAMES.get(str(i)) is not None:
                latest = str(i)
            else:
                break

        return latest

    @staticmethod
    def initialize_album_mapping(upper_limits_file_path : Path) -> None:
        with open(upper_limits_file_path) as f:
            Song.ALBUM_UPPER_LIMITS = json.load(f)

    @staticmethod
    def initialize_album_context(archive_or_album: list[Song]) -> None:
        if len(archive_or_album) == 0:
            return

        Song.ALBUM_INITIAL_INDEX_MAPPING.update(Song._initialize_album_indexes(archive_or_album))
        Song.ALBUM_TOTALS.update(Song._initialize_album_totals(archive_or_album))


    @staticmethod
    def _initialize_album_indexes(archive_or_album: list[Song]) -> dict[str, int]:
        indexes: dict[str, int] = {}
        for song in archive_or_album:
            indexes[song.Discnumber] = min(
                    song.GlobalTrack,
                    indexes.get(song.Discnumber, song.GlobalTrack),
            )
        return indexes

    @staticmethod
    def _initialize_album_totals(archive_or_album: list[Song]) -> dict[str, int]:
        totals: dict[str, int] = {}
        for song in archive_or_album:
            totals[song.Discnumber] = totals.get(song.Discnumber, 0) + 1
        return totals

    def build_payload(self) -> str:

        payload = {}

        for field in Song.FIELDS:
            field_value = getattr(self, field)
            field_value = field_value if field_value else "None"
            payload[field] = field_value

        return json.dumps(payload, separators=(',', ':'))

    def set_tags(self) -> None:

        try:
            tags = ID3(self.path)
        except ID3NoHeaderError:
            # If no tags exist, create a blank ID3 object
            tags = ID3()

        tags.delall("TXXX")
        tags.delall("COMM")
        tags.add(TPE1(encoding=3, text=[self.TPE1]))
        tags.add(TALB(encoding=3, text=[self.TALB]))
        tags.add(TIT2(encoding=3, text=[self.TIT2]))
        tags.add(TRCK(encoding=3, text=[self.TRCK]))
        tags.add(TPE2(encoding=3, text=["QueenPb + vedal987"]))
        tags.add(TDRC(encoding=3, text=[self.TDRC]))
        tags.add(TPOS(encoding=3, text=[self.Discnumber]))

        tags.add(COMM(encoding=3, lang='ved', desc='', text=[self.build_payload()]))
        tags.add(COMM(encoding=2,lang='eng', desc='',text=[self.COMM_ENG]))
        tags.add(COMM(encoding=2,lang='eng', desc='ID3v1 Comment',text=[self.COMM_ENG]))

        tags.save(self.path)

    def set_image(self, image_path: Path):

        if not (image_path.exists() and image_path.is_file()):
            logger.error(f"Invalid image selected. ({image_path})")
            return

        image_data = image_path.read_bytes()

        try:
            tags = ID3(self.path)
        except ID3NoHeaderError:
            tags = ID3()

        image_type = image_path.suffix.strip(".")
        if image_type.lower() == "jpg":
            image_type = "jpeg"

        if image_data and (image_type.lower() in ("jpeg", "png")):

            tags.delall('APIC')

            tags.add(
                APIC(
                    encoding=3,
                    mime=f'image/{image_type.lower()}',
                    type=3,
                    desc='Cover (Front)',
                    data=image_data
                )
            )
            logger.debug("Image added to APIC frame")

            tags.save()

    def set_album_image(self):

        if ALBUMS_COVER_PATH is None:
            return

        cover_image = title_match if (title_match := ALBUM_COVERS.get(self.TitleOG)) else ALBUM_COVERS.get(self.Discnumber, "")

        self.set_image(ALBUMS_COVER_PATH / cover_image)

    def rename(self) -> None:
        new_path = self.path.with_name(self.filename)

        if new_path == self.path:
            return

        if new_path.exists() and new_path.is_file():
            raise FileExistsError(f"{new_path} already exists!\nself-path: {self.path}")
        else:
            os.rename(self.path, new_path)
            self.path = new_path

    def get_hash(self) -> str | None:
        try:
            file_size = self.path.stat().st_size
            if file_size < 3000:
                logger.error(f"{self.path.name} is too small!")
                return None

            with open(self.path, 'rb') as f:
                xxhash = get_audio_hash(f.read(), file_size)
                return xxhash

        except Exception:
            logger.exception("Error")
            return None

    def make_hjson(self, output_folder: Path | str):

        output_folder = Path(output_folder)

        if not (output_folder.exists() and output_folder.is_dir()):
            logger.error(f"Invalid Folder: {output_folder}")
            return

        song_data = {field: value for field in Song.FIELDS if (value := getattr(self, field))}

        if not song_data:
            logger.warning("No data found")
            return

        filename = self.filename.replace(".mp3", ".hjson")
        directory = self.path.parent.name
        output_location = output_folder / directory / filename

        song_data["Special"] = int(self.Special)

        if '.' in self.Version:
            song_data["Version"] = float(self.Version)
        else:
            song_data["Version"] = int(self.Version)

        song_data["GlobalTrack"] = self.GlobalTrack

        if song_data["Special"] == 0:
            del song_data["Special"]

        if "Comment" in song_data and song_data["Comment"] == "None":
            del song_data["Comment"]

        os.makedirs(output_location.parent, exist_ok=True)
        with open(output_location, 'w', encoding='utf-8') as f:
            hjson.dump(song_data, f)
            logger.info(f"hjons made in {output_location}")

    def print_tags(self):

        print("filename: ", self.filename)
        print("TIT2: ", self.TIT2)
        print("TPE1: ", self.TPE1)
        print("TALB: ", self.TALB)
        print("TDRC: ", self.TDRC)
        print("COMM_ENG: ", self.COMM_ENG)
        print("TRCK: ", self.TRCK)

    def embed_lyrics(self, lrc_path: Path | str):
        tags = ID3(self.path)

        embedded_lyrics = set(map(str.strip, get_embedded_lyrics(self.path)))
        # 1. Parse the LRC file into (text, timestamp) tuples

        with open(lrc_path, 'r', encoding='utf-8') as f:
            lyrics = f.read().strip()

        if lyrics in embedded_lyrics:
            return

        bilingual = contains_cjk(lyrics)
        sylt_data = convert_lyric_complex(lyrics=lyrics) if bilingual is True else convert_lyric_simple(lyrics=lyrics)

        language = "jpn" if bilingual else "eng"

        tags.delall("SYLT")
        tags.delall("USLT")

        # 2. Add the SYLT frame
        # type=1 (lyrics), format=2 (milliseconds)
        tags.add(USLT(
        encoding=Encoding.UTF8,
        lang=language,
        text=lyrics.strip()
        ))

        tags.add(SYLT(
            encoding=Encoding.UTF8,
            lang=language,
            format=2,
            type=1,
            text=sylt_data
        ))

        tags.save()
        logger.debug(f"Successfully embedded synced lyrics into {self.path}")

def get_all_mp3_as_obj(directory: Path | str) -> list[Song]:
    """
    Returns as Song objects all mp3 files from a directory and it's sub-directories.
    """
    p = Path(directory)
    return [(Song(f)) for f in p.rglob('*.mp3') if f.is_file()]

def sanitize_filename(filename: str) -> str:
    FORBIDDEN_CHARS = {
        '\\': ' backslash ',
        '/': ' slash ',
        ':': ' ',
        '*': '_',
        '?': ' ',
        '"': "'",
        '<': '[',
        '>': ']',
        '|': '_'
    }

    for char in FORBIDDEN_CHARS:  # noqa: PLC0206
        filename = filename.replace(char, FORBIDDEN_CHARS[char])

    while("  " in filename):
        filename = filename.replace("  ", " ")

    ## some kanji were getting divided into two symbols: ヴ -> ウ  ゙
    filename = unicodedata.normalize('NFC', filename)

    return filename

def get_audio_hash(file: bytes, file_size: int) -> (str | None):
    try:

        footer_size = 0
         # Seek 128 bytes from the end (2)
        if file[-128:-128+3] == b'TAG':
            footer_size = 128

        if (file_size - footer_size - 1_000_000) > 987: # check to prevent negative indexes
            end_index = file_size - footer_size - 1_000_000 ### about a Mb offset for the audio

        else:
            end_index = int(3*(file_size - footer_size)/4)

        start_index = end_index - 987 ### reads a 987 bytes for the hash

        raw_audio = file[start_index:end_index]

        # 4. Hash the raw audio
        return xxhash.xxh64(raw_audio).hexdigest()

    except Exception:
        logger.exception("Error")
        return None
