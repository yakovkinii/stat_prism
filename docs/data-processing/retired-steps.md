# Steps of older versions

Version 1.4.0 replaced several steps. Projects that contain them still open and work as before, but
the steps can no longer be added.

| Older step | Use instead |
| --- | --- |
| Transform Column(s) | {doc}`preprocess`: type, recode, order, normalize |
| Rename Column(s) | {doc}`preprocess`: **Rename...** |
| Invert Scale | {doc}`preprocess`: **Invert (reverse-score)**, or **Invert first** in {doc}`calculate-scale` |
| Outliers within groups, ND outliers | {doc}`outliers`: the **Scope** setting |
| Bootstrap Sensitivity | {doc}`monte-carlo` |

Grouped and ND outlier steps become *Outliers* steps when the project is opened.
