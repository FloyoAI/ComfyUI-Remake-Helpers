"""Remake helpers: five nodes that let one workflow redraw a stretch of a film with a masked Viggle Remake.

They only do arithmetic on frame numbers and pictures. No web requests, no keys, no other node packs, only torch."""
from .remake import RemakePaste, RemakePins, RemakePlan, RemakeWindow, RemakeWindows

NODE_CLASS_MAPPINGS = {"RemakePlan": RemakePlan, "RemakePins": RemakePins, "RemakePaste": RemakePaste,
                       "RemakeWindows": RemakeWindows, "RemakeWindow": RemakeWindow}
NODE_DISPLAY_NAME_MAPPINGS = {"RemakePlan": "Remake Plan", "RemakePins": "Remake Pins", "RemakePaste": "Remake Paste",
                              "RemakeWindows": "Remake Windows", "RemakeWindow": "Remake Window"}
