# beer-style-ranges

Published analytical ranges of beer styles (gravity, extract, bitterness, color,
alcohol) from beer style guides, one CSV file per guide and edition.

- [BJCP Beer Style Guidelines](https://www.bjcp.org/bjcp-style-guidelines/) (BJCP)
- [Brewers Association Beer Style Guidelines](https://www.brewersassociation.org/edu/brewers-association-beer-style-guidelines/) (BA)
- [European Beer Star Category Descriptions](https://european-beer-star.com/ebs-en/wettbewerb/kategorien/) (EBS)

## Layout

```
bjcp/                       BJCP Beer Style Guidelines, one file per edition
  1999.csv
  2004.csv
  ...
ba/                         Brewers Association Beer Style Guidelines
  2014.csv
  2015.csv
  ...
ebs/                        European Beer Star Category Descriptions
  2022.csv
  2023.csv
  ...
beer_style_ranges.py        tool to calculate unpublished quantities and merge the files
bsguide-parser/             project that produces the files from the PDFs of the guides
```

A style is identified by its published name together with the guide (directory) and the edition year (file name).

## Columns

One row per style, one _min/_max pair per quantity:

| Columns | Quantity | Unit |
| --- | --- | --- |
| name | style name | |
| group | group of the guide (empty for EBS) | |
| og_* | original gravity | specific gravity |
| oe_* | original extract | % w/w |
| fg_* | final gravity | specific gravity |
| ae_* | apparent extract | % w/w |
| ibu_* | bitterness | IBU |
| srm_* | color | SRM |
| ebc_* | color | EBC |
| abv_* | alcohol | % by volume |
| abw_* | alcohol | % by weight |
| note | see below | |

The files contain only quantities that a guide publishes. BJCP publishes gravity (SG) and
color (SRM), EBS extract (% w/w) and color (EBC), BA both systems. All three guides publish
alcohol content, BJCP only by volume. Unpublished quantities are not derived, and a style
without limits has empty fields. Values are reproduced verbatim from the guides, including
errors in the sources. BA states several quantities in two units; these figures are partly
mutually inconsistent.

### Open and Missing Bounds

All ranges are closed intervals; an empty field denotes an absent value.

| Published as | _min | _max |
| --- | --- | --- |
| 30–45 | 30 | 45 |
| 30+, > 30, ≥ 30 | 30 | |
| < 5, up to 5 | | 5 |
| a single value 5 | 5 | 5 |
| nothing, n/a, varies or same as base style | | |

BJCP 1999 and 2004 and all BA editions publish ranges of the form 1.074–1.100+. These are stored with
_min = 1.074 and _max = 1.100; the note open marks the maximum as not being an upper limit.

### Notes

The note names the columns it applies to.

| Note | Meaning |
| --- | --- |
| open: og fg | published as a–b+ (maximum is not an upper limit) |
| envelope: abv | several ranges published for variants; _min and _max span all of them |

## Calculation of Unpublished Quantities

### SRM ↔ EBC

de Lange (2016, pp. 225–226):

    EBC = 25 / 12.7 × SRM ≈ 1.968 × SRM        SRM = 0.508 × EBC

### Extract (°Plato) ↔ Specific Gravity

Spedding (2016, pp. 126, 140 f.). Degrees Plato to specific gravity (Eq. 7.7):

    SG = P / (258.6 − P / 258.2 · 227.1) + 1

Specific gravity to degrees Plato, the inverse of the equation above:

    P = 258.6 · (SG − 1) / (1 + 227.1 / 258.2 · (SG − 1))

Check value: 12 °P corresponds to SG 1.04838. The Plato tables end at 20 % w/w.

### ABV ↔ ABW

Spedding (2016, Eq. 7.6), where SG(beer) is the specific gravity of the beer and 0.7907
that of pure ethanol, both at 20 °C / 20 °C:

    ABV = ABW · SG(beer) / 0.7907        ABW = ABV · 0.7907 / SG(beer)

## Filling and Merging

beer_style_ranges.py calculates quantities that a guide does not publish (e.g. EBC from
SRM, original gravity from original extract) and merges editions and guides into a single
table. The output is written to standard output or, with -o, to FILE.

```
python beer_style_ranges.py [--fill] [-o FILE] [SOURCE ...]
```

| SOURCE | Result |
| --- | --- |
| ba/2026 | the edition unchanged |
| bjcp | all editions of a guide, merged |
| *(none)* | all guides and editions, merged |
| bjcp ebs/2026 | arbitrary selection, merged |

| Option | Result |
| --- | --- |
| --fill | calculates unpublished quantities (see below) |
| -o FILE | writes to FILE instead of standard output |

A merged table has the columns guide (bjcp, ba, ebs) and edition (year) in front of the
file columns, e.g. in the row beginning bjcp,2021,American Light Lager,Standard American Beer.

The option --fill calculates a quantity that a guide does not publish from its counterpart
(EBC from SRM, OG from OE, FG from AE, ABV from ABW, and vice versa). Published values are
never changed.

```
python beer_style_ranges.py --fill ba/2026 -o ba-2026-filled.csv
python beer_style_ranges.py --fill -o all.csv
```

## RBR: Mean Apparent Attenuation

The option --attenuation outputs the mean apparent attenuation per source (columns guide,
edition, styles, of, mean). This mean serves as the reference value of the relative
bitterness ratio, RBR = BU:GU · (1 + (ADF − 0.7655)), which Shwayder (2012) defines
using the mean over the BJCP 2008 styles. It can be recomputed for any source:

```
python beer_style_ranges.py --attenuation bjcp/2008 bjcp/2021 ba/2026 ebs/2026
```

The switch --rbr applies the calculation of Shwayder's (2012) spreadsheet. For the BJCP
2008 styles it yields 0.7654 over 73 styles, against 0.7655 in Shwayder's calculation; the
deviation results from four differing style names and the lower OG bound of Imperial IPA
(1.075 in the spreadsheet, 1.070 here).

## References

de Lange, A. J. (2016). Color. In C. W. Bamforth (Ed.), *Brewing materials and
processes: A practical approach to beer excellence* (pp. 199–250). Academic Press.
https://doi.org/10.1016/b978-0-12-799954-8.00011-3

Shwayder, R. (2012, January 13). *Relative bitterness ratio (RBR)* [Forum post].
Homebrew Talk. https://www.homebrewtalk.com/threads/relative-bitterness-ratio-rbr.294593/

Spedding, G. (2016). Alcohol and its measurement. In C. W. Bamforth (Ed.),
*Brewing materials and processes: A practical approach to beer excellence*
(pp. 123–149). Academic Press. https://doi.org/10.1016/b978-0-12-799954-8.00007-1

## License

The CSV files are CC0 1.0 Universal. The ranges originate from the guides listed above;
consult their publishers before using the data.