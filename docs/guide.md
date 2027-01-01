# Guide

How to use every part of [Picture Minute](../README.md).

- [First start](#first-start)
- [Taking the photos](#taking-the-photos)
- [Scanning several prints at once](#scanning-several-prints-at-once)
- [Looking at the results](#looking-at-the-results)
- [Tools](#tools): [rotate](#rotate), [crop](#crop), [erase](#erase), [scratches](#scratches), [faces](#faces), [colour](#colour), [adjust](#adjust), [undo](#undo-and-redo)
- [Captions and years](#captions-and-years)
- [Many photos](#many-photos)
- [Downloading](#downloading)
- [Album](#album)
- [Deleting photos](#deleting-photos)
- [Settings](#settings)
- [Where everything is saved](#where-everything-is-saved)
- [Command line](#command-line)
- [If something goes wrong](#if-something-goes-wrong)
- [Limitations](#limitations)

## First start

The app needs some Python packages (about 100 MB) before it can work. The setup page installs them into the app's own folder and shows the
progress. It also offers the colourising model, which you can leave for later. The app then opens in the same browser tab.

The other tools each need a model too. Download the ones you want in [Settings](#settings).

## Taking the photos

Photograph the prints in daylight, without flash. Leave a little of the album page around each one: its edges are easier to find then.
HEIC (iPhone and Samsung), JPG, PNG, TIFF, BMP and WebP files work, up to 100 MB each. Raw files (DNG) don't.

## Scanning several prints at once

Lay as many prints on the scanner as fit, with a gap of about half a centimetre between them. They don't have to be perfectly straight. Tick
**Several prints on one scan** in the box where you drop the photos, then drop the scans. Every print becomes a photo of its own: `scan.jpg` becomes
`scan_1`, `scan_2` and so on, row by row.

- Prints that touch are told apart only if their edges are not in line, so a gap is safer. The background must have one colour: if the prints have white borders, a dark sheet on top of them helps.
- The corners that were found count as set by hand, so the card says *cropped by hand*. If they are a little off, correct them with [Crop](#crop).
- If fewer than two prints are found, the scan is handled like any other photo.
- The app keeps the prints, not the whole scan, so keep your own scan file if you need it.

## Looking at the results

![Three photos in the app, each with its caption, year and a row of tools](images/cards.jpg)

Click a photo to see it large, then drag the line to compare before and after. **Original** and **Enhanced** above the photos switch all cards at once.

![A photo with a line dragged across it: original on the left, enhanced on the right](images/viewer.jpg)

All tools are beside the large photo, with the caption and the year. **Previous** and **Next**, or the left and right arrow keys, take you
through all the photos that are shown, or only the [chosen ones](#many-photos). You don't have to wait for a photo that is being processed:
go on to the next one. What you typed is saved when you go on.

The grey line below the tools tells what the app did to the photo, such as *cropped* or *no frame found*.

## Tools

A card has four tools in one row, and **More** opens the others. [Settings](#settings) is where you choose which ones are on the cards. Beside the large photo you see all of them.

![The menu that More opens on a card, with Rotate left, Erase, Scratches, Faces, Redo, Download and Delete](images/more.jpg)

**Help**, at the top of the page, has a page for each tool, with a before and after you can drag, and a few tips. The **i** beside a tool
opens the part about it.

**Crop**, **Erase**, **Scratches**, **Faces** and **Adjust** open the photo large, with their controls beside it. When you apply or cancel, you
are back where you started: at the cards, or at the large photo with all its tools. Only after erasing or repairing does the photo always stay open, and shows the progress. Esc cancels too.

### Rotate

The app turns a photo upright by itself when the faces in it make clear which way is up. **Right** and **Left** (on a card, **More → Rotate left**)
turn it by a quarter each time.

### Crop

The app looks for the edges of the print by itself. If it gets them wrong, click **Crop** and drag the four corners into place.
The original photo is then cut exactly there, and its colours are restored as usual. For small steps, select a corner and use the arrow keys;
with Shift the steps are bigger. **Detect frame** looks for the edges again.

![The original photo with four circles on the corners of the print](images/crop.jpg)

### Erase

Paint over what should disappear (an album corner, a scratch, a stain), then press **Erase**. Only the painted spots change.
They are filled in from their surroundings, so avoid faces. To change or remove the strokes later, open the eraser again.
With the keyboard, go to the photo with Shift+Tab: the arrow keys move the brush (hold Shift for bigger steps), and Space starts and stops painting.

![The eraser, with a pole painted over in red](images/erase.jpg)

The photo before and after:

![A log cabin with a tall pole behind it, and the same photo without the pole](images/erased.jpg)

### Scratches

Marks scratches, creases and dust for you. Nothing changes until you press **Repair**, so look through the marks first:
it also takes things like candles, table edges and highlights for scratches. Turn on **Unmark** and touch the marks that should go. What was missed, you can paint over.
Faces are not searched. Finding takes about 5 seconds per photo; erasing many spots can take a few minutes.

### Faces

Makes blurry faces sharp, with a strength you choose. Part of the detail is made up, so people may look a little different than they really
did; a lower strength keeps more of the original face. The colours stay the photo's own.

Close-ups that already have enough detail are left alone, and so are tiny faces in group photos, where the model would only guess.

### Colour

Adds colour to a black-and-white photo; press it again to take the colour away. The colours are plausible guesses, not the real ones.
The lightness, and with it every detail and face, comes from the original photo.

![A black-and-white photo of a steam train, and the same photo in colour](images/colourised.jpg)

**Settings** has two models: the smaller one is faster, the larger one has more natural skin tones.

### Adjust

Sliders for brightness, warmth and contrast, with a live preview. They work on top of the automatic correction. With all three in the middle,
the photo is back to automatic.

![Sliders for brightness, warmth and contrast above a photo](images/adjust.jpg)

### Undo and redo

Your own edits are labels below the tools. Click one to undo just that, or **Undo all** to go back to automatic; the caption and the year stay.
**Redo** processes the photo again and keeps your edits.

## Captions and years

The row with the pencil, under the photo's name, opens the photo with four fields below it:

- **Caption:** where it was, and what happened. Up to 200 characters.
- **People:** who is in the photo, with commas between the names.
- **Who is where**, below the names: shows the faces found in the photo. Click one and write who it is. If you only have a guess, tick **Not sure**: the name gets a question mark.
  The marks are not drawn on the finished picture, but they are saved in the file, and follow if you crop or rotate the photo later.
- **Story:** anything worth telling, up to 2,000 characters. In the finished picture it comes after the caption.
- **Year:** when it was taken. A guess will do, and `1974`, `1974-06` and `1974-06-15` all work.

They are saved when you press Enter, leave the field or close the photo. They are written into the finished picture too, as its description, its
keywords and its date, so other photo apps can find the names, and put it in the right place instead of the day you photographed it. These files need a full date, so a missing
month or day is saved as the first one. If you downloaded the photo earlier, download it again.

To give several photos the same date, see [Many photos](#many-photos).

## Many photos

The search above the photos looks in the file names, captions, names of people, stories and years. Accents and capitals don't matter, and `1974 balaton` finds the photos
that have both.

Tick the box on the photos you want to edit together, or press **Choose all**, which takes only the photos you see: those on this tab that the search shows.
Your choice stays when you search for something else, so it can be collected in several steps. The bar at the bottom has the tools:

![Two chosen photos, and the bar with the tools for them](images/many.jpg)

- **One by one** opens the first chosen photo large, and you go through the others with **Next**. Best for what differs from photo to photo, such as turning.
- **Faces, Colour, Adjust, Redo** and **Undo all** do the same as for one photo, with the same settings for every chosen photo.
- **Detect frame** looks for the edges of the print again, instead of the corners you set by hand.
- **Date** gives them the same date.
- **Download** makes a [ZIP](#downloading), and **Delete** can be undone in one step.

### Done photos

When a photo needs nothing more, press **More → Done** on its card, or **Done** beside the large photo or in the bar at the bottom. It moves from the
**To do** tab to the **Done** tab, and **Not done** brings it back. New photos arrive on **To do**, so **Choose all** there leaves the done ones
alone. Changing tabs clears your choice. The album and **Download all** have the photos of both tabs. To have the button on every card, choose it in [Settings](#settings).

Turn photos on their own cards: they rarely lie the same way.

Photos are processed one after the other. With hundreds of photos, faces and colours can take long: the bar shows how far it is, and **Stop** ends the
work after the current photo. The rest stays as it was. **Cancel** on a photo gives up only that one: it stops within a few seconds, and the photo stays as it was. New photos that were not copied yet wait on their cards until you press **Redo**.

## Downloading

**More → Download** on a card saves that photo, **Download all** in the top corner every finished one, and **Download** in the bar the
[chosen ones](#many-photos). A window asks what you need, and remembers it for the next time:

![The download window with the format, size, quality and file name](images/download.jpg)

- **Format:** JPG opens everywhere. PNG loses nothing when it is edited and saved again, but is about four times larger. WebP is smaller than JPG,
  but some older programs can't open it.
- **Size:** full size for printing, or smaller for screens and sending. Photos are never enlarged.
- **Quality:** 95% is what the app keeps. Below about 75%, flaws can show.
- **File name:** the original one, or the date and the caption, such as `1974-06 Grandma in the garden.jpg`. If one of them is missing, the rest is used.

The caption, the names, the story and the date are inside the file in every format, but not every program shows them, least of all in PNG and WebP.
The finished photo in the app stays in full size and in the best quality.

Several photos come in a ZIP, in which those with a date are in a folder for each year:

```
enhanced-photos.zip
├── 1961/
│   └── IMG_0012.jpg
├── 1974/
│   ├── IMG_0003.jpg
│   └── IMG_0007.jpg
└── IMG_0021.jpg        no date yet
```

The photos are prepared while the ZIP is downloading. In full size as PNG or WebP, that takes one or two seconds for each.

## Album

Shows all finished photos as a book. Turn the pages with the arrows, the arrow keys or by swiping, and click a photo to see it large.
Swipe there too, or use the arrow keys, to go on to the next photo. The pencil changes the caption and the year.
Photos with a date come first, year by year. Long captions are cut to two lines here.

**Cover** changes the title and the colour of the cover. The browser remembers them.

![An open photo album with captions below the photos](images/album.jpg)

## Deleting photos

The app never deletes a photo by itself. **Delete** removes both the original and the enhanced picture, and **Undo** brings them
back with their edits. It asks first; **Settings → Ask before deleting photos** turns the question off.

**Settings → Photos on this computer** shows how much space the photos take, and has more:

- **Originals – Delete all:** the enhanced photos stay, but they can't be edited any more. You can still look at them and download them.
- **Enhanced photos – Delete all:** if the original is still there, **Redo** makes the photo again with your edits.
- **Deleted photos – Restore** brings back everything you deleted. A photo is left out if another one has its name now.
- **Deleted photos – Delete for good** frees up the space. This can't be undone.

## Settings

![The settings, with the language, the appearance, the tools on the cards and the photos](images/settings.jpg)

- **Language:** English, German, French, Spanish or Hungarian. At first the app follows your browser.
- **Appearance:** light, dark, or the same as the system.
- **Tools on the cards:** choose up to four. The others are under **More**.
- **Models:** download the optional tools, choose the colourising model, or **Remove** one to free up space. An interrupted download
  continues where it stopped. New versions of the models arrive with new versions of the app.
- **Storage:** move the models to another folder or drive.
- **Photos on this computer:** how much space they take, and [deleting](#deleting-photos) them.

## Where everything is saved

Everything is in the app's own folder, on your own computer. Photos you drop on the page are copied there.

```
picture-minute/
├── photos/
│   ├── originals/      your photos, never changed
│   │   └── _edits/     your edits, captions and dates, one small file per photo
│   ├── enhanced/       the finished pictures, as JPG
│   └── deleted/        what you deleted, until you choose Delete for good
├── models/             the downloaded models, unless you chose another folder
└── settings.json       your choices in Settings
```

Closing the browser loses nothing that is already on a card. Photos still waiting to be copied would be left out, so the browser asks before closing the page.

To make a backup, copy the `photos` folder. To move to a newer version of the app, copy `photos` and `models` into its folder before the first start.
Versions before 1.15 kept the photos in `original-pictures` and `enhanced`; copy these two instead, and the app moves them to their new place.

## Command line

Put the photos in `photos/originals/` and run this with the Python that has the packages:

```
.venv/bin/python enhance.py          # macOS and Linux
.venv\Scripts\python enhance.py      # Windows
```

The results are saved in `photos/enhanced/`. Your saved edits are used here too.

| Option | What it does |
| --- | --- |
| `IN_DIR OUT_DIR` | uses other folders |
| `--no-rotate` | turns automatic rotation off |
| `--debug` | draws the detected crop in green and saves it in `photos/enhanced/_debug/` |

If two photos differ only in their extension (`photo.heic`, `photo.jpg`), the results are named `photo.heic.jpg` and `photo.jpg.jpg`.
The date of the phone photo is kept unless you gave another one.

`start.py` takes `--port 9000` to use another port and `--no-browser` to leave the browser closed.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| *Python 3.11, 3.12, 3.13 or 3.14 is needed* | Install 3.14 from [python.org](https://www.python.org/downloads/latest/python3.14/). Newer ones don't have all the packages yet. On Windows, tick **Add python.exe to PATH** in the installer. |
| macOS doesn't open `start.command` | Allow it in **System Settings → Privacy & Security**, or run `sh start.command` in Terminal. |
| On Linux, the first start fails with a message about `venv` | `sudo apt install python3-venv` on Debian and Ubuntu |
| On Linux, a message about `libGL.so.1` | `sudo apt install libgl1` on Debian and Ubuntu |
| The page says it can't reach the server | The terminal window was closed. Start the app again and reload the page. |
| The page looks broken after updating the app | An older copy is still running. Close its terminal window and start the app again. |
| A download stops halfway | Press **Download** again, it continues where it stopped. |
| The crop is wrong | Press **Crop** and set the corners by hand. |
| A caption is missing from a downloaded photo | It was downloaded before you wrote the caption. Download it again. |

## Limitations

- If no face is visible (people from behind or from the side), the photo is not turned upright automatically. Turn it by hand.
- Some of the album page may remain around the edges, especially with wavy prints. Use **Crop** for these.
- Glare, scratches and tears are not repaired by themselves. Use **Scratches** and **Erase** for these, except on faces.
