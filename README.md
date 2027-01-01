# Picture Minute

**Turns phone photos of old paper prints into clean, straight, colourful pictures. Free, and everything runs on your own computer.**

Lay the family album on the table, photograph the pages with your phone, and drop the photos into the app.

![A faded print on a dark album page, and the same photo cropped, straightened and with its colours restored](docs/images/before-after.jpg)

## What it does

For every photo, by itself:

- **Crops** the print out of the shot and corrects the perspective
- **Cuts a scan apart** if you tell it that there are several prints on it
- **Turns it upright**, when the faces in it make clear which way is up
- **Restores the colours**: faded tones, red or magenta cast; grey and sepia prints become clean black and white
- **Cleans it up** gently: contrast, noise and sharpness, keeping some of the photo's own grain

When you ask for it:

- **Erase** album corners, scratches and stains; the app can find the scratches for you
- **Colourise** black-and-white photos
- **Sharpen** blurry faces
- **Adjust** brightness, warmth and contrast
- **Download** as JPG, PNG or WebP, in the size you need
- Add a **caption**, the **names** of the people and a **year**, saved in the picture file too
- Turn the pages of a **photo album** made from your photos

Faces and the content of a photo are never repainted unless you ask for it, and the original files are never changed.
The app speaks English, German, French, Spanish and Hungarian.

| Erase what is in the way (here the pole) | Colourise black-and-white photos |
| --- | --- |
| ![A log cabin with a tall pole behind it, and the same photo without the pole](docs/images/erased.jpg) | ![A black-and-white photo of a steam train, and the same photo in colour](docs/images/colourised.jpg) |

| Compare before and after | Turn the pages of the album |
| --- | --- |
| ![A photo with a line dragged across it: original on the left, enhanced on the right](docs/images/viewer.jpg) | ![An open photo album with captions below the photos](docs/images/album.jpg) |

## Installation

You need [Python 3.14](https://www.python.org/downloads/latest/python3.14/) (3.11 to 3.13 work too, 3.15 does not yet) and an up-to-date browser. Then
[download the latest release](../../releases/latest) (**Source code**) and unpack it, or clone this repository.

| System | How to start it |
| --- | --- |
| **Windows** | Double-click `start.bat`. When installing Python, tick **Add python.exe to PATH**. |
| **macOS** | Double-click `start.command`. If macOS blocks it, allow it in **System Settings → Privacy & Security**, or run `sh start.command` in Terminal. |
| **Linux** | Run `./start.command` in a terminal. Debian and Ubuntu may need `sudo apt install python3-venv` first. |

The first start opens a setup page in the browser, which downloads the rest and shows its progress. After that the app opens at
`http://127.0.0.1:8765`. To stop it, close the terminal window.

The app is tested on all three systems, and the page in Chrome, Firefox and Safari's engine.

## Using it

1. **Drop your photos** on the page, several at once if you like.
2. **Look through the results.** Click a photo and drag the line across it to compare before and after.
3. **Correct what needs it** with the tools below the photo; **More** has the rest of them. Every edit can be undone.
4. **Add captions and years** with the pencil, while someone still remembers.
5. **Download** the photos one by one, or all of them as a ZIP.

![Three photos in the app, each with its caption, year and a row of tools](docs/images/cards.jpg)

The [guide](docs/guide.md) explains every tool with pictures, the command line, and what to do if something goes wrong.

## Privacy

Your photos never leave your computer. Everyone who uses the app has their own photos, in its `photos` folder. There is no account, no tracking and no cloud service, and the page can only be reached from the
computer it runs on. The app goes online only to download its packages and the models you choose. The location (GPS) in a phone photo is
left out of the finished picture.

## Models

Only the face detector comes with the app. The others are optional downloads, checked against a fixed checksum.

| Used for | Model | Size | Licence |
| --- | --- | --- | --- |
| Turning photos upright | [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) | 230 KB, included | [MIT](models/face_detection_yunet_LICENSE.txt) |
| Colourising | [DDColor](https://github.com/piddnad/DDColor), [tiny](https://huggingface.co/asdfljku/ddcolor-tiny-onnx) or [large](https://huggingface.co/irhamtri/ddcolor-onnx) | 242 or 470 MB | Apache-2.0 |
| Erasing | [LaMa](https://github.com/advimman/lama), [ONNX version](https://huggingface.co/opencv/inpainting_lama) | 93 MB | Apache-2.0 |
| Finding scratches | [Bringing Old Photos Back to Life](https://github.com/microsoft/Bringing-Old-Photos-Back-to-Life), [ONNX version](https://huggingface.co/Saimon8420/old-photo-scratch-detection-web) | 75 MB | MIT |
| Sharpening faces | [GFPGAN](https://github.com/TencentARC/GFPGAN), [ONNX version](https://huggingface.co/neurobytemind/GFPGANv1.4.onnx) | 340 MB | Apache-2.0, with parts for **non-commercial use only** |

## Development

Plain Python and JavaScript, with no build step. [docs/development.md](docs/development.md) describes how the app is put together, how to run the
tests, how to **add a language** and how to publish a version. What changed in each version is in [CHANGELOG.md](CHANGELOG.md).

## Licence

[MIT](LICENSE): free to use, change and share. The models have their own licences, listed [above](#models).

---

The photos on this page are public-domain pictures from the 1940s by Russell Lee and Jack Delano (Farm Security Administration / Office of War
Information, Library of Congress). They were faded and placed on an album page by computer to show what the app does.
