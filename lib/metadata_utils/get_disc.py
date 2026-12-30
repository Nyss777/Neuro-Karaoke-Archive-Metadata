import hjson
import bisect
from pathlib import Path
from metadata_utils.CF_Program import Song

disc_map : dict[str, str] = {}

def get_all_hjson_as_obj(directory: Path | str) -> list[Song]:
   """
   Returns as Song objects all hjson files from a directory and it's sub-directories.
   """
   p = Path(directory)
   return [(Song(f, allow_incompatible=True)) for f in p.rglob('*.hjson') if f.is_file()]

with open("../../disc_upper_limits.json", encoding='utf-8') as f:
    disc_map = hjson.load(f)

def divide_discs(undivided_songs: list[Song]):
    natural_discs : list[Song] = []
    artificial_discs : list[Song] = []
    for song in undivided_songs:
        if song.Date < disc_map["2"] or (song.Date == disc_map["2"] and song.Track_Info[0] == "50"):
            natural_discs.append(song)
        else:
            artificial_discs.append(song)

    return natural_discs, artificial_discs

def get_artificial_disc(d: dict[str, str], date: str):
    disc_mapping = d.copy()
    del disc_mapping["2"] # remove disc 2 since there is a date overlap between disc 2 and 3

    keys = list(disc_mapping.keys())
    bounds = list(disc_mapping.values())
    i = bisect.bisect_left(bounds, date)  # first upper bound >= date
    return keys[i] if i < len(keys) else None

def get_natural_disc(d: dict[str, str], date: str):
    disc_mapping = d.copy()
    if date <= disc_mapping["1"]:
        return "1"
    else:
        return "2"

if __name__ == "__main__":
    songs = get_all_hjson_as_obj("../..")
    natural_discs, artificial_discs = divide_discs(songs)

    for song in natural_discs:
        if song.Discnumber != (new := get_natural_disc(disc_map, song.Date)):
            print(f"Error: {song.Discnumber} vs {new} for {song.filename}")
            print(f"Cover: {song.CoverArtist}; Version: {song.Version}")

    for song in artificial_discs:
        if song.Discnumber != (new := get_artificial_disc(disc_map, song.Date)):
            print(f"Error: {song.Discnumber} vs {new} for {song.filename}")
            print(f"Cover: {song.CoverArtist}; Version: {song.Version}")


