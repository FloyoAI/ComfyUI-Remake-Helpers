# ComfyUI-Remake-Helpers

Five small nodes that let one ComfyUI workflow redraw a stretch of a film with a masked Viggle Remake and put the result back into the film.

They only do arithmetic on frame numbers and pictures. They make no web requests, read no keys or files, and run no other node by name. The only dependency is torch, which ComfyUI already installs.

## Install

Copy this folder into `ComfyUI/custom_nodes/` and restart ComfyUI. The nodes appear under `video/remake`.

The node names are the same as in the earlier combined pack (`RemakePlan`, `RemakeWindows`, `RemakeWindow`, `RemakePins`, `RemakePaste`), so a workflow built with that pack opens with this one unchanged. Do not install both packs together: they would register the same names.

## The nodes

- **Remake Windows**: takes the film frame where the change begins and the frame where the film takes over again, and cuts that stretch into windows of at most `longest` frames (294 by default). Each window after the first starts inside the part the previous one has already redrawn, so the changed look carries across. It returns the number of windows (for a loop), the plan, and the list of frames to edit, so the edited pictures for every window can be made in one go.
- **Remake Window**: inside the loop, gives one window's numbers: first frame, length, start and length in seconds (for trimming the sound), the frames kept untouched at each end, and which frame the window ends on.
- **Remake Plan**: the same numbers as Remake Window for a single stretch, without a loop. The length must be 17n+5 frames, from 90 to 345.
- **Remake Pins**: takes the edited pictures and their film frame numbers and returns `ref_1` to `ref_4` and `pins` for Viggle Remake Conditioning. It keeps only the frames that fall inside this window, so it can be handed the pictures of every window. It also fills the prompt with the picture numbers and times. With `looks` connected (text, one line per look: `<film frame>: <look>`), it writes the look in force at each edited frame into the prompt.
- **Remake Paste**: puts the redrawn window back into the full film through its mask, with a soft edge, eased in after the kept start and out before the kept end. Film pixels of `protect_color` (a green screen) are never replaced. `refuse_grey` stops the run when the redraw left the filled area flat grey on many frames, and `skip_flat` keeps the film's own picture on the few frames where it did. `match_color` and `match_light` bring the new picture's colour and broad light back to the film's. Frames outside the stretch are returned untouched.

## Files

- `__init__.py`: registers the five nodes
- `remake.py`: the nodes
- `util.py`: four small helpers they share (resize, blur, reading the looks text)
