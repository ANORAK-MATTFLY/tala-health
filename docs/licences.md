# Licences (read before any commercial use)

| Model | Code | Weights | Commercial use | In the app? |
|---|---|---|---|---|
| Mammo-CLIP (cancer detector) | CC BY-NC-SA 4.0 | CC BY-NC-SA 4.0 | **No.** Internal evaluation only until BatmanLab grants permission | **Yes** |
| Mammo-FM preprocessor | Apache 2.0 | — (we don't use its weights) | Allowed | Yes (DICOM decoding) |
| Mammo-FM model | Apache 2.0 | Custom academic licence based on CC BY-NC 4.0 | **No.** Industry use, including internal evaluation, needs written permission | No |
| Mirai (risk) | MIT | MIT | Allowed | No (removed 2026-12-14; still installed in `../Mirai`) |
| MedSAM | Apache 2.0 | Apache 2.0 | Allowed | No |
| Breast MRI (Hirsch et al.) | Apache 2.0 | CC BY-NC-SA 4.0 | **No** | No |
| MedGemma 1.5 | — | Health AI Developer Foundations terms | Allowed under Google's terms | No |
| MedGemma mammogram LoRA | — | Inherits HAI-DEF | Community fine-tune: one person, 326 contrast-enhanced cases. Treat as a demo | No |
| Sybil (lung cancer risk, chest CT) | MIT | MIT | Allowed, with its notice | Yes: its network, rewritten in `chest/infrastructure/sybil_net.py`, and its weights in the full installers |
| TotalSegmentator (`lung_nodules`, chest CT) | Apache 2.0 | Apache 2.0 for this task; others need a paid licence | Allowed | No: only tried. Without a graphics chip, a Mac needs 37 GB of memory for it |
| Sybil's example scan (a patient of LIDC-IDRI) | — | Check the terms at The Cancer Imaging Archive before giving it to anyone | Tests on our computers only | No |
| CMMD dataset (demo cases, evaluation) | — | CC BY 4.0 | Allowed, with attribution | Yes (demo cases) |

**The app's installers contain the Mammo-CLIP code and weights, and so do the model packages (`tala-model-*.zip`).** The `Update` ones have
its code only. Giving one to a hospital is distributing them, not internal
evaluation: wait for BatmanLab's written answer, or replace the model first. The licence texts and credits are in the
installed `tala-server` folder, under `_internal/licences` (from `packaging/NOTICE.txt`).

The hospital server's installer (`TALA-Health-Server-Setup.exe`) contains no model, so this does not apply to it. It contains
PostgreSQL (PostgreSQL License) and psycopg (LGPL 3.0), both allowed in a commercial product: keep its `NOTICE.txt`.

**TALA Central makes licences for hospitals, but does not change the above**: selling one is commercial use of Mammo-CLIP, not
allowed without BatmanLab's agreement.

They also contain GDCM (BSD, Apache 2.0), which reads compressed DICOMs. The other usual choice, pylibjpeg-libjpeg, is under
the GPL: do not add it.

The app's installers also contain Redis 7.2, the last version under the BSD licence: check the terms before moving to a later one.

The app contains the Space Grotesk typeface (SIL Open Font License 1.1), used for titles: allowed in a commercial product.
Its licence text is bundled with it (`client/assets/fonts/OFL.txt`).

**The app currently contains no detection model that can be shown to clients or sold.** The permission request
to BatmanLab is drafted in `correspondence/batmanlab_licence_request.md`. Until they answer, a commercial
detection product (Lunit INSIGHT MMG, ScreenPoint Transpara, Therapixel MammoScreen) is the legal route for
client demos.
