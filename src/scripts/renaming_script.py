import json
import os
import sys
from pathlib import Path
from typing import cast

import hjson
from metadata_utils.CF_Program import Song

# Define the path where the Action writes the file
# GitHub Actions usually puts it here relative to the repo root
INPUT_JSON_PATH = ".github/outputs/all_changed_files.json"



def get_metadata(hjson_path: Path) -> (dict[str, str | int | float] | None):
    try:
        with open(hjson_path, 'r', encoding='utf-8') as f:
            metadata = cast(dict[str, (str | int | float)], hjson.load(f))
        return metadata
    except Exception as e:
        print(f"Error processing {hjson_path}: {e}")
        return None

def main():
    
    REPO_ROOT = Path(__file__).resolve().parents[2]
    upper_limits_path = REPO_ROOT / "disc_upper_limits.json"

    if not upper_limits_path.is_file():
        raise FileNotFoundError(f"Expected {upper_limits_path} in the repo root")

    # 1. Read from the file instead of ENV
    if os.path.exists(INPUT_JSON_PATH):

        c = ""
        try:
            with open(INPUT_JSON_PATH, 'r', encoding='utf-8') as f:
                c = f.read()
                f.seek(0)
                files = json.load(f)

        except Exception as e:
            print(f"JSON File Parsing Error: {e}")
            print(c)
            return

    else:        
        print(f"No changed files log found at {INPUT_JSON_PATH}")
        with open(sys.argv[1]) as f:
            files = [line.rstrip("\n") for line in f if line.strip()]

    print(f"Processing {len(files)} files...")

    songs = [Song(file, allow_incompatible=True) for file in files]

    Song.initialize_album_mapping(upper_limits_path)
    Song.initialize_album_context(songs)
    print(Song.ALBUM_INITIAL_INDEX_MAPPING)

    for song_obj in songs:

        new_stem = song_obj.filename[:-4] # removes the suffix
        new_filepath = song_obj.path.with_stem(new_stem)
        
        if song_obj.path.name == new_filepath.name:
            continue
        
        if new_filepath.exists():
            print(f"Cannot rename: Target {new_filepath.name} already exists.")
            continue

        print(f"Renaming: [{song_obj.path.name}] -> [{new_filepath.name}]")
        song_obj.path.rename(new_filepath)

if __name__ == "__main__":
    main()
