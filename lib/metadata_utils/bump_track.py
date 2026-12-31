from metadata_utils.CF_Program import Song
from metadata_utils.calculate_total import get_total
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
songs.sort(key=lambda d: (d["Discnumber"], d["Track"]))

album_totals = get_total(songs)

for i, song in enumerate(songs):
    song["Track"] = i + 1
    path = song["source_path"]
    del song["source_path"]
    with open(path, 'w', encoding='utf-8') as f:
        hjson.dump(song, f)

# Later, for example:
# for song in songs:
#     print(song["Track"], song["source_path"])

