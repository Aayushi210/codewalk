# SplitMate

SplitMate splits shared costs between friends. You create a group, add who paid for what, and it tells you a short list of payments that settles everything.

## Run it

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open http://127.0.0.1:8000 in your browser.

## Run the tests

```bash
pytest
```
