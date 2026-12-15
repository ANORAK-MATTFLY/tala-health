# Sample mammograms

Two complete exams to try or demonstrate the app: 4 images each, the two views (CC and MLO) of both breasts.

| Folder | Expected result | Biopsy |
|---|---|---|
| `mammograms/1_suspect` | Left breast: **image suspecte**. Right breast: pas de signe suspect | Cancer in the left breast (mass and calcifications), nothing found in the right. Woman of 50 |
| `mammograms/2_sans_signe` | Both breasts: **pas de signe suspect** | Benign mass in each breast. Woman of 37 |

**In the app:** sign in, then drop one whole folder on the window, or choose its 4 images with "Importer une mammographie".
One exam at a time: the app takes 4 images at most.

## Use them honestly

- They were chosen among exams the model gets right: each has the median score of its group (323 cancers caught with the
  other breast clear; 50 benign exams without any alert). They show a typical correct answer, not how often it is right.
- The model misses about half of the cancers in our evaluation, and has never been tested on African patients. Say so
  in a demo. Figures: [the main README](../README.md).
- They are not a clinical test: use them to check that the app works.

## Source

The Chinese Mammography Database (CMMD), patients D2-0211 and D1-0894, de-identified by its publisher. Files unchanged,
only renamed. Licence: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit to give when sharing them:

> Cui, C., Li, L., Cai, H., Fan, Z., Zhang, L., Dan, T., Li, J., Wang, J. (2021). The Chinese Mammography Database (CMMD):
> An online mammography database with biopsy confirmed types for machine diagnosis of breast cancer. The Cancer Imaging
> Archive. https://doi.org/10.7937/tcia.eqde-4b16

**Never add images from a hospital's patients here.** `.gitignore` blocks DICOM files everywhere else.
