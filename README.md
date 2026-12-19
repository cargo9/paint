# Paint

A small image editor for Linux with a dark glass look. It is made for quick jobs: mark up a screenshot, crop a photo, put several pictures on one canvas, or just draw. Written in Python with GTK 3 and cairo.

![Paint window with a text label, an arrow and an ellipse over a picture](docs/screenshot.png)

## Features

- **Objects stay editable.** Shapes, arrows, text and pasted pictures sit on top of the canvas. You can move, resize or delete them until you merge them into the canvas, even after the image was saved and reopened.
- **Double-click to edit.** With the cursor tool, double-click an object to change its color, opacity, size, text, font or line width. All changes made in the panel are undone with one `Ctrl+Z`.
- **Smart shapes.** Draw a rough circle, box, line or arrow with the brush and hold still for half a second: it turns into a clean, editable shape. Keep holding and drag to adjust it.
- **Copy text from a picture.** Press `C`, then drag over the words, as in Google Lens. Runs locally with tesseract.
- **Smart guides** (`S`): objects snap to the center and edges of the canvas and of each other. Off by default.
- **Ruler** (`M`): hover to see the gap between edges in pixels, or drag to measure. Off by default.
- **Projects.** Save as `.paint` to keep everything editable in one file.
- **Easy file handling.** Open or import files with a dialog, drag them into the window, paste from the clipboard, or start from a screenshot.
- **Tools:** brush, highlighter, eraser, fill, line, arrow, rectangle, ellipse, text, pixelate (to hide private data) and color picker.
- **Image operations:** crop, trim, resize, change canvas size, rotate, flip.
- **Formats for saving:** PNG, JPEG, WebP, BMP, TIFF, AVIF, GIF, ICO.
- **Any keyboard layout.** Shortcuts use physical keys, so they also work in a Russian or Ukrainian layout.

## Install

Arch Linux:

```sh
sudo pacman -S --needed python-gobject python-cairo python-numpy python-pillow gtk3 librsvg
git clone https://github.com/cargo9/paint.git
cd paint
./install.sh
```

The script adds the `paint` command to `~/.local/bin`, an icon, an app menu entry and the `.paint` file type. The command is a symlink to this folder, so keep the folder; `git pull` is enough to update. To remove everything, run `./install.sh --uninstall`.

Optional:

| Program | Used for |
|---|---|
| `maim` | new image from a screenshot (X11) |
| `tesseract` and `tesseract-data-eng` (or other languages) | copying text from pictures |
| `imagemagick` | opening formats that GdkPixbuf cannot read |
| a compositor, such as `picom` | transparent window background |

## Usage

```sh
paint                  # empty canvas
paint photo.jpg        # open a file
paint --screenshot     # select a screen area and edit it
paint --clipboard      # open the image from the clipboard
```

## Shortcuts

| Key | Tool | Key | Tool |
|---|---|---|---|
| `V` | cursor: select and move | `A` | arrow |
| `B` | brush | `R` | rectangle |
| `H` | highlighter | `O` | ellipse |
| `E` | eraser | `T` | text |
| `G` | fill | `P` | pixelate |
| `L` | line | `I` | color picker |

| Key | Action |
|---|---|
| `Ctrl+N` / `Ctrl+O` / `Ctrl+I` | new / open / import a picture onto the canvas |
| `Ctrl+S` / `Ctrl+Shift+S` | save / save as |
| `Ctrl+Alt+S` | save as project |
| `C` / `M` / `S` | copy text / ruler / smart guides |
| `Ctrl` while dragging | ignore the guides |
| `Ctrl+Z` / `Ctrl+Shift+Z` | undo / redo |
| `Ctrl+C` / `Ctrl+X` / `Ctrl+V` | copy / cut / paste |
| `Ctrl+Alt+V` | new image from the clipboard |
| `Ctrl+D` | duplicate the object |
| `Ctrl+M` | merge all objects into the canvas |
| `Ctrl+R` / `Ctrl+Shift+X` | resize / crop |
| `[` / `]` | smaller / bigger brush or text |
| `F` | filled shapes on / off |
| arrows, `Shift`+arrows | move the object by 1 / 10 px |
| `+` / `-` / `0` / `1` | zoom in / out / fit / 100% |
| hold `Space` | pan |

## How it works

The document is one cairo surface for pixels plus a list of objects (`Shape`, `Text`, `Picture`) drawn over it. Undo keeps up to 40 snapshots (fewer on very large canvases, to limit memory). The pixel surface is copied only when it changes, so moving objects does not use extra memory.

Large images stay smooth because the screen is drawn from half-size copies, and a brush stroke only repaints the area around the pen. Saving always uses the original pixels.

A `.paint` file is a zip with the canvas, the objects as JSON, and a preview.

### Editable exports and privacy

When you save an image that has objects, Paint keeps an editable copy in `~/.local/share/paint/exports` and finds it again by the hash of the image. The image file itself never contains the objects, so nobody can remove a box you drew over a password. A `.paint` file does contain everything, so do not send one if you covered something private. The copies stay on your computer (the last 60, up to 400 MB); delete the folder to forget them.

```
paint.py               window, canvas, tools
shapes.py              stroke to shape recognition
project.py             .paint files and editable copies of exported images
ocr.py                 text recognition through tesseract
tests/                 python3 -m unittest discover tests
data/                  icon, menu entry, file type
install.sh             per-user install and uninstall
```

## License

[MIT](LICENSE)
