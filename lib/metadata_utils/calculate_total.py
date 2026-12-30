from metadata_utils.CF_Program import Song
from pathlib import Path
import hjson

### Prof of concept

def get_all_hjson_as_obj(directory: Path | str) -> list[Song]: 
    """
    Returns as Song objects all hjson files from a directory and it's sub-directories.
    """
    p = Path(directory)
    return [(Song(f, allow_incompatible=True)) for f in p.rglob('*.hjson') if f.is_file()]

total_mapping: dict[str, int] = {}

songs = get_all_hjson_as_obj("../../.")
for song in songs:
    if total_mapping.get(song.Discnumber) is None:
        total_mapping[song.Discnumber] = 1
    else:
        total_mapping[song.Discnumber] += 1

print(total_mapping)
