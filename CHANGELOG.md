# Changelog

From 2.0.0 on, every version is a `vX.Y.Z` tag with a GitHub release, created automatically from its section below.

## 2.4.1 – 2027-01-01

- **Scratches** shows on the photo that it is searching, and its button is called **Repair**.
- After **Repair** or **Erase**, the photo stays open and shows the progress, also when the tool was started from a card.

## 2.4.0 – 2027-01-01

- **Who is where**: the button below the names shows the photo with the faces it found. Click one and write who it is; a name can be marked as not sure, and gets a question mark. The places are saved in the picture file too, where programs such as digiKam and Lightroom find them, and they follow when you crop or rotate the photo later.

## 2.3.0 – 2027-01-01

- **The story of a photo**: a field for longer text below the caption, the names and the year. It is saved in the picture file as well, under the caption, and the search looks in it.

## 2.2.0 – 2027-01-01

- **Names of the people** have a field of their own beside the caption and the year. They are saved in the picture file too, where other photo apps find them as people and keywords, and the search looks in them.

## 2.1.0 – 2027-01-01

- **Scan several prints at once.** Tick **Several prints on one scan** before you drop the scans: every print is cut out and becomes a photo of its own. Leave a small gap between the prints on the scanner.
- **Mark photos as done.** They move to a tab of their own, so **Choose all** takes only the photos you still work on.
- **Crop**, **Erase** and **Faces** no longer process the photo again if you changed nothing.

## 2.0.0 – 2026-12-25

**The first public version.** Picture Minute turns phone photos of old paper prints into clean, straight, colourful pictures. It is free, and everything runs on your own computer.

- **By itself**, it crops the print out of the shot, turns it upright, restores faded colours and cleans the picture up gently. The original files are never changed.
- **When you ask for it**, it erases stains and scratches, colourises black-and-white photos, sharpens blurry faces, and adjusts brightness, warmth and contrast. Every edit can be undone.
- **For the whole family**: captions and years, a photo album to turn the pages of, and download as JPG, PNG or WebP, one by one or all in a ZIP.
- **Private**: no account, no tracking and no cloud service. Your photos never leave your computer.
- In English, German, French, Spanish and Hungarian, on Windows, macOS and Linux.

You need Python 3.11 to 3.14. Download **Source code (zip)** below, unpack it, and double-click `start.bat` on Windows or `start.command` on macOS; on Linux run `./start.command`. The [README](https://github.com/gabro89/picture-minute#installation) has the details, and the [guide](https://github.com/gabro89/picture-minute/blob/main/docs/guide.md) explains every tool.

The models for erasing, colourising and faces are optional downloads in Settings. Parts of the one for faces are for non-commercial use only.

Compared with 1.30.0 nothing changes in how the app works.

## 1.30.0 – 2026-12-25

- **Choose which tools are on the cards**, up to four of them, in Settings. The others are under **More**.

## 1.29.0 – 2026-12-25

- The tools on a card take **one row** instead of three, so more photos fit on the screen. **More** opens the others; the large view still shows all of them.
- In every window the main button comes first, and Cancel after it.

## 1.28.2 – 2026-12-25

- The first install works with Python 3.11 again. It failed with the older installer that comes with it.
- Python 3.15 is too new: one of the packages can't be installed on it yet. The app now says which Python to get, instead of failing in the middle of the setup.

## 1.28.1 – 2026-12-25

- **Scratches** is a tool of its own: it marks scratches, creases and dust, and you check them before they are erased.
- The cards and the large view have **the same tools, in the same order**. What was done to the photo is below them, so they stay where they are.
- The large view has the same size for every photo.
- **Deleting asks first.** The question can be turned off in the window itself, and in Settings. Undo works as before.
- **Settings → Appearance:** light, dark, or the same as the system.
- While a photo is processed, it says so in one place, on the photo itself. After a single photo there is no message at the top any more.
- While a tool is open, Cancel is the only way out: Close did the same.
- In the comparison, a label goes away together with its picture.
- The **eraser** works with the keyboard too: the arrow keys move the brush, Space starts and stops painting.
- The frame around the button or field you reach with the Tab key is easier to see.
- With larger letters set in the browser, the search field and the controls beside the large photo grow too.
- The labels on photos and the Original / Enhanced switch are easier to read.
- A **progress bar** along the lower edge of a photo shows how far its processing is, on the card and in the large view.
- **Cancel** on a photo that is being processed or waiting. It stops within a few seconds, and the photo stays as it was.
- What the app did by itself, such as *cropped* or *rotated 90°*, is always on the card. So far it was gone when the page was opened again.
- New **Help**: a page for each tool with a large before and after you can drag, and a better example for faces.
- The introduction at the first start is gone: the page itself tells what to do.
- The closed **album** lies in the middle, and opens from there.
- Cancel and Apply of a tool are always side by side below its name.
- The place to drop photos is **twice as high**, so it is easier to hit.
- Tidier header and Settings on a phone.
- A photo that was deleted while its caption or date could not be saved does not come back as an empty card.
- A tool used right after the page has loaded no longer asks for a model that is there already.
- Scratches found after the tool was closed no longer appear in the eraser when it is opened for the same photo.
- A photo waiting in the queue can't be rotated: it could end up in the queue twice.
- One damaged file among the enhanced photos no longer keeps the whole page from loading. **Redo** makes it again.
- **Security:** text hidden in the files of a photo folder you got from someone else could run as code on the page. It is shown as plain text now.

## 1.26.0 – 2026-12-25

- Calmer cards: **Original / Enhanced** is only above the photos, and switches all of them at once.
- The large view always compares with the **line you drag**. The Side by side view is gone.
- **Redo** is beside the large photo and in the bar for chosen photos. A card has it only when its photo is not processed yet.
- A thin line on the card separates the caption and the year from what was done to the photo.
- **Crop** and **Erase** work on the large photo too, with their buttons beside it. No tool opens a second window for one photo any more.
- The place to drop photos is only **one row** once there are photos, so more of them can be seen.
- A tool started from a photo's card takes you **back to the cards** when you apply or cancel it. Started beside the large photo, it takes you back there.
- Your edits are tidy **labels** on the card and beside the large photo, each with an × to undo it. **Undo all** is below them when there are two or more.
- **Add caption and year** is paler on the card than a caption or a year you have given.

## 1.24.0 – 2026-12-25

- **Adjust** and **Faces** no longer open a second window: their sliders are beside the large photo, and Adjust shows every change on it at once. For several chosen photos they still have a small window.

## 1.23.0 – 2026-12-25

- A photo clicked in the **album** opens large with only its caption, without the original and the tools. Swipe or use the arrow keys to see the next one, and the pencil to change the caption.
- **Cover** in the album: give it your own title, such as the name of the family, and choose from four colours. The app remembers both.
- The cover looks more like that of a real book, with a spine and pages below it.
- The large view shows with a **spinner** that the photo is being processed.

## 1.20.0 – 2026-12-25

- **Help** in the header: what the tools do, with small before and after pictures, and the tips that used to be in Settings.
- An **i** in Sharpen faces, Adjust and beside the colourising models opens the explanation of that tool.
- A short **introduction** at the first start, in three steps. You can skip it, and open it again from Help.

## 1.19.0 – 2026-12-25

- **Go through your photos one by one** in the large view, with **Previous** and **Next** or the arrow keys: the chosen photos, or all that are shown.
- All tools are beside the large photo: rotate, crop, erase, faces, colour, adjust, undo, download and delete, next to the caption and the year. You can go on to the next photo while one is being processed.
- **One by one** in the bar for several photos starts with the chosen ones.
- **Download** asks what you need: JPG, PNG or WebP, full size or smaller, the quality, and whether the files keep their names or are called after the date and the caption, such as `1974-06 Grandma in the garden.jpg`. The expected size is shown, and your choice is remembered.
- The caption and the date are in the file in every format.
- A ZIP starts downloading at once and is made on the way, so it needs neither memory nor space twice. If something goes wrong, the browser tells that the file is not whole.
- The bar for several photos has no rotation any more: photos rarely lie the same way. Turn them on their cards, or one by one.

## 1.17.0 – 2026-12-25

- **Search** by file name, caption and year. Accents and capitals don't matter.
- **Choose several photos** with the box on their cards, or all that are shown, and edit them together: rotate, find the frame again, sharpen faces, colourise, adjust the light, give a date, redo, undo, download or delete. **Undo** brings back everything deleted in one step.
- A bar shows how far the work is, and **Stop** ends it after the current photo.
- **Original** and **Enhanced** can be switched on all cards at once.
- Dating several photos at once has moved from the photo's window to the same bar.
- **Download all** is much faster with hundreds of photos and needs little memory.
- Fixed: downloading while photos were processed asked whether to leave the page.
- Fixed: on a busy Windows computer the page could open without the photos.

## 1.16.0 – 2026-12-25

- **Delete a photo** with the bin on its card. **Undo** brings it back.
- **Settings** shows how much space your photos take and where they are. All originals or all enhanced photos can be deleted there.
- Deleted photos can be restored until you choose **Delete for good**. The app never deletes a photo by itself.
- When only the original is deleted, the enhanced photo stays: it can be viewed, downloaded and seen in the album, but not edited.
- The page tells that your photos stay on this computer, and asks before closing while photos are still waiting.

## 1.15.0 – 2026-12-25

- The app speaks **German, French and Spanish** too, and so does the setup page. Each language is one file, so adding another needs no code.
- **Tidier folders:** your photos are in `photos/originals` and the results in `photos/enhanced`. The app moves the old folders there at the first start.
- **Download all** puts photos with a date in a folder for each year.
- Fixed: the hints in the caption and year fields were always in English.
- Fixed: on narrow cards the names of the tools ran into each other in some languages.
- Fixed: screen readers did not say what the light and face sliders change.
- The page is tested in Chromium, Firefox and WebKit, and the [guide](https://github.com/gabro89/picture-minute/blob/main/docs/guide.md) has pictures.

## 1.14.1 – 2026-12-25

- Picture Minute is open source now, under the MIT licence.

## 1.14.0 – 2026-12-25

- **Captions:** write who is in the photo and where it was taken. The album shows them, and they are saved in the downloaded file too.
- The caption and the year have their own row with a pencil on the cards, apart from the edits. It opens the photo, where both can be typed.
- Dating several photos at once has moved there too: **Date several photos…**.
- **Album** can be opened before there are finished photos: its cover tells what will appear there.
- The arrows of the album are on the two sides of the book.
- The tools on the cards are in three groups, with more room between the file name and what is below it.
- **macOS and Linux:** `start.command` starts the app, and the tests run on these systems too.
- A new README with pictures, and a [guide](https://github.com/gabro89/picture-minute/blob/main/docs/guide.md) to every tool.
- Giving a photo a date no longer makes its previews load again.

## 1.13.0 – 2026-12-25

- **Album:** all finished photos in a book with pages to turn, ordered by the dates you gave them.

## 1.12.0 – 2026-12-25

- The app speaks Hungarian too: choose the **Language** in **Settings**. At first it follows your browser.
- **Settings** has a few **Tips and tricks**.

## 1.11.0 – 2026-12-25

- **Noise reduction** keeps some of the photo's own grain, so skin no longer looks painted. Photos you already have change when you press **Redo**.

## 1.10.0 – 2026-12-25

- **Before and after:** click a photo and drag the line across it to compare the original with the enhanced one. **Side by side** shows the two as before.

## 1.9.0 – 2026-12-25

- **Add date** can date several photos at once: tick them in the same window.

## 1.8.0 – 2026-12-25

- **Add date**, under the photo's name, sets when the photo was really taken, so photo albums sort it correctly. The year is enough.

## 1.7.0 – 2026-12-25

- **Adjust:** sliders for the brightness, warmth and contrast of each photo, with a live preview.

## 1.6.0 – 2026-12-25

- **Eraser:** **Find scratches** marks scratches, creases and dust by itself. You check the marks before anything is erased. Faces are left out. The model (75 MB) is downloaded in **Settings**.
- **Eraser:** **Unmark** removes single marks by touching them, and **Undo** takes back any change, not only the last stroke.

## 1.5.0 – 2026-12-25

- **Settings** shows the version and size of each model, and downloaded models can be removed.
- The models can be moved to another folder or drive. The free space is shown there, and checked before a download.
- Models are downloaded in an exact version, so a change at the source can't break the download.

## 1.4.3 – 2026-12-25

- The app is now called **Picture Minute**, like its repository.
- The photo stays visible while it is rotated or processed again, and switching between **Original** and **Enhanced** is instant once both have loaded.
- **Eraser:** closing it with Esc or Cancel asks first if you have painted something new.
- **Keyboard:** the large view can be opened from the keyboard, and the focus no longer gets lost after an edit or during a download.
- Small buttons and the crop corners are easier to hit, especially on a touchscreen.
- **Security:** other websites can no longer check which photos you have or show the app inside their own page, and a file is only opened if its content is a supported photo format, whatever its name says.

## 1.4.2 – 2026-12-25

- **Eraser:** long scratches are filled faster, and spots that were already erased are not computed again when you rotate, colourise or erase something else.
- A damaged file is refused at upload instead of staying in `original-pictures/`.
- `python enhance.py > log.txt` no longer stops at a photo with a letter such as ő in its name.

## 1.4.1 – 2026-12-25

- No visible change: the page is split into HTML, CSS and JavaScript files, and the code that loads and saves photos has its own file.
- A new installation no longer picks up future major versions of the packages, which might not work with the app.

## 1.4.0 – 2026-12-25

- **Eraser:** long scratches are filled in pieces, so no blurred stripe is left behind, and far less memory is used.
- An interrupted upload no longer leaves half a photo in `original-pictures/`, and a crash while saving no longer damages the previous result.
- The app notices that a model has been downloaded even if you closed Settings meanwhile.
- 16-bit greyscale scans are no longer completely white.
- A damaged edits file no longer blocks its photo: the photo goes back to automatic, and the file is kept as `.damaged`.
- The preview is refreshed when a photo is replaced by an older file with the same name.
- Uploaded photos keep their exact name, even if it contains `%20` or similar.

## 1.3.2 – 2026-12-25

- Opening another photo no longer shows the previous one while the new one is loading: a spinner is shown instead. The same goes for the crop and eraser windows.
- Photos with letters such as ő or ű in their name can be downloaded.
- **Redo** works on a photo whose upload or first processing failed.
- An old error message disappears when the photo is rotated.

## 1.3.1 – 2026-12-25

- No visible change: the image processing code is split into smaller files (cropping, colours, tools).

## 1.3.0 – 2026-12-25

- **Undo one by one:** your edits (crop, rotation, colour, eraser, faces) are listed under the file name. Click one to undo only that, or **Undo all**.
- Face sharpening leaves tiny faces in group photos alone: there the model made up details, such as glasses.

## 1.2.0 – 2026-12-25

- **Faces:** makes blurry faces sharp with a strength you choose. It is off unless you ask for it, because part of the detail is made up. Runs locally and is free. Download it once in Settings (340 MB).

## 1.1.0 – 2026-12-25

- Removed AI rotation and with it the paid providers and API keys. Nothing is sent to any online service any more.
- The setup page says what it is doing while the packages are being unpacked, when no percentage is known.

## 1.0.0 – 2026-12-25

First release.

- Crops prints out of phone photos, turns them upright and restores their colours, in the browser or on the command line.
- Manual crop, rotation and optional local colourising, saved for each photo.
- **Eraser:** paint over an album corner, scratch or stain and it disappears. Runs locally and is free. Download it once in Settings.
- Setup page that installs everything on the first start.
- The app shows its version next to its name.
