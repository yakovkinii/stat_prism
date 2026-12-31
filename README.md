<img src="./resources/banner.png" alt="StatPrism"/>

[![Documentation](https://img.shields.io/badge/read-TheDocs-eee?logoColor=black)](https://stat-prism.readthedocs.io/en/latest/)
[![Homepage](https://img.shields.io/badge/homepage-StatPrism-000000?logoColor=white)](https://www.yakovkinii.com/stat_prism/)
![License](https://img.shields.io/badge/license-GPL_3.0-00ff00)
![Language](https://img.shields.io/badge/language-Nuitka_python-3776AB?logoColor=white)
![Supported Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS-ffffff?logoColor=black)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24532261.svg)](https://doi.org/10.5281/zenodo.24532261)


StatPrism is statistical software for researchers and students in the social and
behavioral sciences (psychology, sociology, and related fields). It is used through a
point-and-click interface, without writing code.

The primary features distinguishing StatPrism from the competitors are the following.

* StatPrism simplifies and automates basic data manipulation tasks, such as calculating and inverting scales.
* StatPrism provides analytical (tables), visual (plots), and verbal (plain text) results of data analysis.
* StatPrism aims at producing high-quality publication-ready material.
* The results in StatPrism are automatically converted to the APA format.
* StatPrism opens Excel, CSV, SPSS, Stata, SAS, and jamovi files.

StatPrism is under active development; features and output may change between versions.

## Documentation

The full user guide is at **https://stat-prism.readthedocs.io/en/latest/** (also in
Ukrainian). It covers importing data, every data-processing step, all analyses,
and exporting results to Word.

Video guide is available on YouTube: **https://www.youtube.com/@statprism**.

## Running from source

Requires Python 3.9. On Windows, in the repository folder:

```
py -3.9 -m venv venv_39
venv_39\Scripts\python -m pip install -r requirements.txt
venv_39\Scripts\python launcher.py
```

On macOS:

```
python3.9 -m venv venv_39
venv_39/bin/python -m pip install -r requirements.txt
venv_39/bin/python launcher.py
```

## License

StatPrism is free and open-source software, licensed under the **GNU General Public License
v3.0 or later** — see [LICENSE](LICENSE).

## Privacy

This program will not transfer any information to other networked systems unless specifically
requested by the user or the person installing or operating it.

## Credits

Developed by the StatPrism Team (Copyright 2023–2026): O. K. Balashevych (model
specification), N. V. Petrova (testing & QA), and I. I. Yakovkin (software development &
project management). Project page: https://www.yakovkinii.com/stat_prism/

## Citing StatPrism

If you use StatPrism in your research, please cite it (see [CITATION.cff](CITATION.cff) —
GitHub's "Cite this repository" button generates APA/BibTeX from it):

> Balashevych, O. K., Petrova, N. V., & Yakovkin, I. I. (2023). *StatPrism* (Version 1.4.1)
> [Computer software]. https://doi.org/10.5281/zenodo.24532261
