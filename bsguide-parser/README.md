# bsguide-parser

Reads the beer style ranges and the texts about each style from the PDF of a
BJCP, BA or EBS guide edition and writes them as CSV or JSON. The guide and the
edition are read from the PDF. The CSV files of the data set in the parent
directory are produced this way.

Requires Python 3.9 or later and pdftotext (poppler-utils).

## Installation

```
pip install ./bsguide-parser
```

## Usage

```
bsguide-parser [--guide bjcp|ba|ebs] [--format csv|json [--no-description]] INPUT.pdf [OUTPUT]
```

Without OUTPUT the result is written to standard output. The option --guide
names the guide if the PDF is not recognised. The command is also available as
python -m bsguide_parser.

```
bsguide-parser ba-2026.pdf ba/2026.csv
bsguide-parser --format json ba-2026.pdf ba-2026.json
```

## Formats

The format csv is the file of the data set, see the README of the repository.

The format json has one object per style with its ranges and the text the guide
prints about it:

```json
{
  "guide": "bjcp",
  "edition": "2021",
  "styles": [
    {
      "name": "Alpha Lager",
      "group": "Test Lager",
      "ranges": {
        "og": {"min": "1.060", "max": "1.075", "open_upper": true},
        "srm": {"min": "5", "max": "22", "envelope": true},
        "abv": {"min": "4.5"}
      },
      "description": "Overall Impression: A test lager.\nAroma: Low malt aroma.",
      "examples": "Invented Brewery Alpha, Imaginary Works Pale"
    }
  ]
}
```

- A range holds the bounds as the guide prints them; a bound the guide does not
  print is left out.
- open_upper: the maximum is no upper limit (1.060-1.075+).
- envelope: the guide prints several ranges for variants of the style, min and
  max span all of them.
- description: the text about the style, one paragraph per line. BJCP and BA
  start a paragraph with its label (Aroma:); the tags of BJCP are left out.
- examples: the beers the guide names (BJCP Commercial Examples, EBS Typical
  Examples), comma separated.

The keys description and examples are left out where the guide prints none, and
with --no-description.

The texts are those of the guides and are subject to the copyright of their
publishers.

## Development

```
pip install -e . --group dev
pytest
```
