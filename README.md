# Codewalk

Codewalk turns any codebase into a guide that is easy to learn from. Give it a folder, a `.zip` file or a GitHub link, and it creates one HTML page with:

- a **map** of the project, from the screen down to the database
- **requests to follow**, from the click on the page to the last function, with the code at every stop
- the **current step highlighted**: on the map, in the list of stops, and on the exact line of code that leads to the next stop
- a **chat**: ask a doubt in your own words, and it answers and shows that part of the guide
- a **learning path**: which files to read, in which order, with questions to check yourself
- every file and function explained, with links to what it uses and what uses it
- how to run the project, words to know, and practice tasks

## Try it online

**[Open Codewalk](https://aayushi210.github.io/codewalk/)**, paste a link to a public GitHub repository, and read the guide. There is nothing to install. For private code, choose a `.zip`: it is read in your browser and is not uploaded.

You can also share a guide by its address, like `https://aayushi210.github.io/codewalk/?repo=pallets/flask`, or look at [a finished example](https://aayushi210.github.io/codewalk/docs/).

The online version reads up to 700 files of a project, and GitHub allows about 60 projects an hour from one network. Install Codewalk for larger projects or for explanations by Claude.

## Install it

You need Python 3.10 or newer, and Git if you want to use GitHub links.

```bash
pip install -e .
```

## Use the web app

```bash
codewalk serve
```

Open http://127.0.0.1:8765, then paste a GitHub link or choose a `.zip` file. Links to a branch, and short ones like `owner/repository`, work too.

## Use the command line

```bash
codewalk explain path/to/project
codewalk explain https://github.com/owner/repository -o guide.html
codewalk explain sample/splitmate
```

Codewalk only reads the project. It never runs the project's code.

## Clearer explanations with Claude (optional)

Without AI, explanations come from the code's own comments, names and README. With `--ai`, Claude rewrites them in simpler words and adds a short story of how the parts work together. This sends the project's code to the Claude API and uses paid credits.

```bash
pip install -e ".[ai]"
export ANTHROPIC_API_KEY=your-key        # Windows PowerShell: $env:ANTHROPIC_API_KEY="your-key"
codewalk explain path/to/project --ai
```

Claude changes only the words. The map and the requests always come from the code. Set `CODEWALK_MODEL` or use `--model` to choose another model.

## The chat

| Where you open the guide | Who answers |
| --- | --- |
| Web app with `ANTHROPIC_API_KEY` set | Claude, using your key. Your question and parts of the project's code are sent to the Claude API. |
| Published as a Claude artifact that allows Claude | Claude, using the viewer's own Claude usage |
| Anywhere else, such as a saved HTML file | A built-in finder that searches the guide, without AI |

If Claude cannot answer, the finder takes over. Both can only show parts that exist in the guide.

## How it works

```
source.py          gets the files (folder, zip or GitHub)
   ↓
scan.py            keeps the useful files and hides passwords and keys
   ↓
parse_python.py    finds functions, classes, routes and calls
parse_braces.py    does the same for JavaScript, TypeScript, Java, C#, Go and PHP
   ↓
link.py            connects files, calls, and page requests to server routes
   ↓
guide.py           writes the map, the requests, the learning path and the tasks
   ↓
ai.py              (optional) asks Claude for clearer words
   ↓
render.py          puts everything into templates/guide.html
```

`pipeline.py` runs these steps in order. `cli.py` and `web.py` start it on your computer. The online version is `index.html` and `worker.js`: they run the same Python code in the browser with Pyodide, through `browser.py`.

## Limits

- Python is read with Python's own parser. The other languages are read with patterns, which can miss unusual styles of code.
- Ruby, Rust, Kotlin, Swift, C and C++ files are listed, but their functions are not explained.
- A call is followed only when the code makes clear which function it reaches. Calls chosen while the program runs can be missing.
- The web app is made for your own computer. Before you put it on the internet, add login, rate limits and a job queue.

## Run the tests

```bash
pip install -e ".[dev]"
pytest
```
