# Development

Plain Python and JavaScript, with no build step and no framework.

## Run it from the source

```
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt      # on Windows: .venv\Scripts\python
.venv/bin/python start.py --port 9000 --no-browser
```

Changes in `ui/` show when you reload the page. After changes in Python, start the app again.

## How it is put together

| File | What it does |
| --- | --- |
| `start.py` | starts the app; serves the setup page while packages are missing |
| `app.py` | the server behind the page: photos, edits, downloads, settings |
| `web.py` | what the two servers share, such as refusing requests from other sites |
| `enhance.py` | the automatic enhancement, and the command line |
| `cropping.py` | finds the edges of the print |
| `photos.py` | reads and writes image files, their dates and captions, and the saved edits |
| `deleting.py` | deletes photos, brings them back, and measures the space they take |
| `downloads.py` | converts finished photos for downloading, and makes the ZIP |
| `tools.py`, `colours.py` | the models: erasing, scratches, faces, colourising |
| `installer.py` | installs packages and downloads models |
| `config.py` | version, folders, settings and the list of models |
| `ui/` | the page: `index.html`, `app.css`, `app.js`, the setup page and the translations |

`start.py`, `web.py`, `installer.py` and `config.py` run before the packages are installed, so they use only the standard library.

A finished picture is always made again from the original and the saved edits. That is why every edit can be undone, and why the originals never change.

## Tests

```
python test.py                                  # everything but the page, about 10 seconds
playwright install chromium                     # once
pytest test_page.py                             # the page, in a real browser
pytest test_page.py --browser firefox --headed  # another browser, visible
pytest test_page.py --browser-channel chrome    # the Chrome that is installed already
```

Both make their own photos in a temporary folder and never touch yours. `test_page.py` also checks that the texts fit in every language, on narrow and wide screens.

`python test_install.py` is the first start of a new user: the launcher, the setup page, a photo, and a second start, in a temporary folder. It downloads about 350 MB. GitHub Actions runs it on all three systems when something changes that the setup needs.

## Add a language

1. Copy `ui/lang/de.json` to a file named after the language's two-letter code, such as `ui/lang/it.json`.
2. Set `name` to what the language calls itself, such as `Italiano`.
3. Translate the right-hand side of every line in `texts`. The left-hand side is the English text and stays as it is.
4. Run both tests.

The language is then in **Settings**, and it is chosen by itself in browsers that use it. No code has to change.

`{}` stands for something that is filled in, such as a number or a file name. `{*}` is filled in too, and is translated itself.
Both must stay, in the same order. The labels of the tools (`Left`, `Crop`, `Erase`…) have little room, so keep them short.

New texts in the page need a line in every language file; `test.py` lists the missing ones. Corrections to the existing translations are welcome.

## Publish a version

Raise `VERSION` in `config.py`, add its section to `CHANGELOG.md` and push to `main`. GitHub Actions runs `test.py` on Windows, macOS and Linux and
`test_page.py` in Chromium, Firefox and WebKit. If all of them pass, it creates the tag and the release, with the section as its description.
Pushes that keep the version only run the tests.
