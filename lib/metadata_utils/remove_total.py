from metadata_utils.CF_Program import Song
from pathlib import Path

def get_all_hjson_as_obj(directory: Path | str) -> list[Song]: 
    """
    Returns as Song objects all hjson files from a directory and it's sub-directories.
    """
    p = Path(directory)
    return [(Song(f, allow_incompatible=True)) for f in p.rglob('*.hjson') if f.is_file()]


songs = get_all_hjson_as_obj("../../.")
for song in songs:
    song.Track = song.Track_Info[0]
    song.make_hjson(song.path.parents[1].resolve())

