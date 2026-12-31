from metadata_utils.CF_Program import Song
from collections import OrderedDict
import os
import hjson
from pathlib import Path

def get_all_hjson_as_obj(root: str):
    p = Path(root)
    songs = []
    for f in p.rglob("*.hjson"):
        if f.is_file():
            with f.open("r", encoding="utf-8") as fh:
                song = hjson.load(fh)
            song["source_path"] = str(f.resolve())  # absolute path as a string
            songs.append(song)
    return songs

songs = get_all_hjson_as_obj("../..")

def rename_key(od, old, new):
    """Return a new OrderedDict with `old` renamed to `new`, in the same position."""
    return OrderedDict((new if k == old else k, v) for k, v in od.items())

for song in songs:
    path = song["source_path"]
    del song["source_path"]
    new = rename_key(song, "Track", "GlobalTrack")
    with open(path, 'w', encoding='utf-8') as f:
        hjson.dump(new, f)
