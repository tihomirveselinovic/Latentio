Latentio MLR validation - Mplus inputs
======================================

1. Open test1.inp, test2.inp and test3.inp in Mplus 8.3 and run them.
   (The data files are in ../data; the inputs point there.)
2. Keep the outputs test1.out, test2.out and test3.out in this folder.
3. Run:   python validation/python/compare_results.py
   The report validation/VALIDATION_REPORT.md then shows Python (independent),
   Latentio and Mplus 8.3 side by side.

The data are public: Holzinger & Swineford (1939) and Bollen (1989), as
distributed with the R package lavaan.
