# Customize framing

Start with [the built-in layouts](../src/oshi_clip/templates). Each file has separate arrays for vertical `9x16` (1080 × 1920) and horizontal `16x9` (1920 × 1080).

| Layout | Use when | Check |
| --- | --- | --- |
| `fullscreen` | You need the entire scene | Small game text on a phone |
| `talking` | A central speaker stays in one place | Face, hair and hands during movement |
| `gaming` | A presenter occupies the lower right | Presenter location, chat overlays and game UI |

## Make a custom cut

Copy one array into a top-level `panels` field in your project. This overrides the selected layout for that edit. This example places the game above a lower-left presenter on a vertical canvas.

```json
{
  "accent": "#62E7D2",
  "panels": [
    {"box": [28, 232, 1024, 576], "fit": "contain"},
    {"box": [306, 840, 468, 560], "fit": "cover", "region": [0, 0.44, 0.25, 0.56]}
  ]
}
```

- `box` uses output pixels in the order x, y, width, height. Use even integers within the canvas.
- `region` uses source fractions in the same order. The full source is `[0, 0, 1, 1]`. Divide a measured crop's x and width by source width, and its y and height by source height.
- `contain` fits the whole region inside the box. `cover` fills the box with a centered crop.
- Use one to four panels. Later panels appear above earlier ones. Keep clear of the title and bottom captions.
- `accent` sets the title and inset frame color. Speaker name colors come from `speakers` with the accent as fallback.

Render and inspect multiple points. If the speaker moves out of the box, widen the region or switch to fullscreen. Remove `panels` to restore the preset. For a reusable layout, keep the array as a JSON snippet in your own workspace. To contribute a new built-in, add both aspect ratios, register the layout in `video.py` and extend the tests.
