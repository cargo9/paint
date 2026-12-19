# Paint

A small image editor for Linux with a dark glass look. It is made for quick jobs: mark up a screenshot, crop a photo, put several pictures on one canvas, or just draw. Written in Python with GTK 3 and cairo, in a single file.

![Paint window with a text label, an arrow and an ellipse over a picture](docs/screenshot.png)

## Features

- **Objects stay editable.** Shapes, arrows, text and pasted pictures sit on top of the canvas. You can move, resize or delete them until you save to an image file or merge them yourself.
- **Double-click to edit.** With the cursor tool, double-click an object to change its color, opacity, size, text, font or line width. All changes made in the panel are undone with one `Ctrl+Z`.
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

The script adds the `paint` command to `~/.local/bin`, an icon and an app menu entry. The command is a symlink to this folder, so keep the folder; `git pull` is enough to update. To remove everything, run `./install.sh --uninstall`.

Optional:

| Program | Used for |
|---|---|
| `maim` | new image from a screenshot (X11) |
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

The document is one cairo surface for pixels plus a list of objects (`Shape`, `Text`, `Picture`) drawn over it. Undo keeps up to 40 snapshots. The pixel surface is copied only when it changes, so moving objects does not use extra memory.

```
paint.py               the whole application
data/                  icon and app menu entry
install.sh             per-user install and uninstall
```

## License

[MIT](LICENSE)
