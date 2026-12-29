"""Loads and saves the assignment list to/from the local assignments.json file,
so data persists between program runs."""
import json
import os
from assignment import Assignment
 
DATA_FILE = "assignments.json"  # constant: name of the JSON file used for storage
 
 
def load_assignments():
    """
    Loads assignments from the data file.
    Returns an empty list if the file doesn't exist yet or is unreadable.
    """
    if not os.path.exists(DATA_FILE):
        return []
 
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
        return [Assignment.from_dict(item) for item in raw_data]
    except (json.JSONDecodeError, KeyError, ValueError):
        print(" >> WARNING: Data file was unreadable or corrupted. Starting with an empty list.")
        return []
 
 
def save_assignments(assignments):
    """Writes the current list of assignments to the data file as JSON."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump([a.to_dict() for a in assignments], f, indent=2)