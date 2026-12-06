# Cinzel MK

**Cinzel with Macedonian Cyrillic.** A free, open-source extension of [Cinzel](https://github.com/NDISCOVER/Cinzel) by Natanael Gama that adds the full Macedonian alphabet.

![Specimen](documentation/specimen.png)

## Character set

- Uppercase: А Б В Г Д Ѓ Е Ж З Ѕ И Ј К Л Љ М Н Њ О П Р С Т Ќ У Ф Х Ц Ч Џ Ш
- Lowercase (small caps, like the original Cinzel): а б в г д ѓ е ж з ѕ и ј к л љ м н њ о п р с т ќ у ф х ц ч џ ш
- Also: Ѐ ѐ Ѝ ѝ
- All Latin characters of the original Cinzel

Weights: Regular, Medium, SemiBold, Bold, ExtraBold, Black.

## Download and install

Download the `.ttf` files from [`fonts/ttf`](fonts/ttf) (or from the Releases page).

- **macOS:** double-click a `.ttf` file and click **Install Font**.
- **Windows:** right-click a `.ttf` file and choose **Install**.

## How it was made

The Cyrillic letters are built from Cinzel's own parts (stems, serifs, bowls and arms), so they match the Latin design. Kerning is copied from similar Latin letters. The build scripts are in [`scripts`](scripts) (Python + fontTools): `python3 finalize.py` builds all weights from the Cinzel variable font.

## License

This font is licensed under the [SIL Open Font License 1.1](OFL.txt). It is free to use, including commercially, and free to modify and share. It may not be sold by itself.

Cinzel MK is a modified version of Cinzel. Copyright 2020 The Cinzel Project Authors. It is not affiliated with or endorsed by the original authors.
