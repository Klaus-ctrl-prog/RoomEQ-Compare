# 4. RoomEQ-Compare 0.2.0
[Download · RoomEQ-Compare-0.2.0.zip](https://github.com/Klaus-ctrl-prog/RoomEQ-Compare/releases/download/v0.2.0/RoomEQ-Compare-0.2.0.zip)

[Deutsch](README.md) · [Changes](CHANGELOG.md) · [MIT](LICENSE) · [Security](SECURITY.md) · [Feedback](https://github.com/Klaus-ctrl-prog/RoomEQ-Compare/issues/new?template=feedback-en.yml)

How close is each channel to your target? RoomEQ-Compare shows the error before and after a change at the main seat and at other positions. Whether the difference is audible remains an open question.

## View the example without installing software

1. Extract the entire ZIP to a local folder. Open the **RoomEQ-Compare** folder inside it.
2. In Brave, press **Ctrl+O** and select **[en.html](Berichte/en.html)** in **Berichte**. For German, choose [de.html](Berichte/de.html). Both pages work offline without Python, REW, Spatial or audio hardware.
3. Look for **SYNTHETIC** at the top. In the **Main** row, target error falls from 3 to 1 dB on the left and from 2.4 to 0.8 dB on the right. A negative Δ means less error. These figures do not tell you how loud to listen.

![Main seat error falls by 2 dB on the left and 1.6 dB on the right.](images/en.svg)

The example uses three artificial seats and four frequencies from 20 to 160 Hz. Its threshold is 0.1 dB. Below the channel tables, the report shows the left and right difference per frequency band. These values do not affect the verdict. A dash or an omitted band indicates missing data. Printing uses a light background.

## Calculate the example yourself

On Windows with Python 3.12 and Tk, open **RoomEQ-Compare.pyw**. If Windows has no file association for it, run this command in PowerShell from the **parent** of RoomEQ-Compare.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/RoomEQ-Compare.pyw
~~~

Select **English report**, then **Demo**. After two matching checks ten seconds apart, Compare creates or verifies the report. The demo finishes when the report is ready. **Open report** checks the saved file again and opens it in Brave. For German, clear **English report** and click **Demo** again.

If Brave is missing, the report stays on disk. Only then does **Open in default browser** appear as a separate choice. If the file changes or Brave fails to start, Compare does not switch browsers automatically.

For the command line, use a **new** output folder in the same parent directory. The result is **FirstReport/RoomEQ-Compare.html**. Source files stay unchanged.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py -o FirstReport --en
~~~

## View two of your own REW text files

**UNVERIFIED · curves only.** Text reader tested with one pair of exports from REW 5.40 Beta 156. The check covered the values read from the files. In that pair, some text values at and above 16.6 kHz differed from REW API levels by at most 0.017 dB. Use two existing frequency responses for one channel at one seat.

1. In REW, use **File → Export measurement as text** to save each measurement separately. Use the same measurement resolution and frequency range. Export without smoothing or an active SPL reference. Keep the measurement headers.
2. Open **RoomEQ-Compare.pyw → REW files**. Select **English report** and choose one local file each for **Before** and **After**. Compare reads and checks the files, then saves the preview automatically. **Swap** reverses the order. **Open report** displays the saved page in Brave. Changing languages creates a new report.
3. **Back** returns to the main window. Previews are stored separately in **RoomEQ-Compare/Vorschau** under the output location described below. No approval or completion file is created.

The reader expects one REW measurement per file, with Hz, SPL(dB) and an optional phase column. Phase is ignored. Each file is limited to 16 MiB and 300,000 data rows. Combined files, duplicate curves, invalid rows and detected channel or seat conflicts are rejected. Missing information remains unknown. Check the pairing yourself.

With matching grids, known matching smoothing and compatible level information, Δ shows the level after minus the level before. If **both** files omit the level reference, the preview displays **Level reference not specified**. The difference and mean then describe only the exported numbers. A shared reference cannot be verified. If only one file specifies a reference or the entries conflict or are unclear, only the curves are shown. Titles, target levels and file names do not establish the reference.

**Plot and table only.** If both exports explicitly state no smoothing, Compare averages dB over a 1/12-octave window. Equal octave spans carry equal weight. Levels are linear between samples on a log frequency axis. At the edges only the available range contributes. This may hide narrow dips and differ from REW smoothing. If either export is smoothed or its smoothing is unknown, neither curve receives extra smoothing. The table shows the actual frequencies selected. The mean and volume notice use the original exported levels.

Every printed page carries **UNVERIFIED**. The mean from 500 to 2000 Hz weights both octaves equally. It is omitted for incomplete coverage or gaps over 1/6 octave. A change of at least 1 dB in either direction prompts a note about a possible volume change. No levels are adjusted and no claim is made about audibility.

## Verified comparison and limitations

**Two REW texts are insufficient for this workflow.** There is no direct MDAT import. A calibrated run with real hardware is still pending. Compare checks files. It does not start REW, play audio or send filters to devices.

- **Completed comparison**. The input folder contains Abschluss.json, L, R and Seiten. An independently verified text file outside the input contains only the SHA-256 digest of Abschluss.json. This works without Spatial. If the result is unclear, check the source and the receipt. Never derive a new receipt from disputed files.
- **[Three archives](ARCHIVE.md)**. Compare reads REW-Archiv-1 without a Spatial installation. Only the **wohnzimmer** profile is supported, with P01 to P07, L by the window and R facing the hall. Other profiles or unverified roles stop the comparison. Independently verified instructions covering order, setup, target and filters are still required. A tool to issue this receipt is pending.

For a completed comparison you can also use the following command from the parent directory containing **Results** and **Receipt.txt**.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py Results -o Report --receipt Receipt.txt --en
~~~

In the window, select **Folder** and **Receipt**, then **Start**. Use **Practice** only for artificial data. Monitoring checks every ten seconds and requires two matching states. Missing files remain pending. A verified conflict, two consecutive identical errors, 360 checks or one hour ends monitoring. Use **Stop** or **Esc** to cancel. A calculation in progress may still finish.

The window stores logs and reports in **%LOCALAPPDATA%/RoomEQ-Compare** or in **RoomEQ-Compare** under your home folder. Folders starting with **offen-** are incomplete. Reports may include seat IDs and setup information. Check reports and logs for personal information before sharing.

## Check the package

Use a freshly extracted copy. Run this in the **parent** of RoomEQ-Compare. **CompareCheck** must be a new folder. The script checks the file list, scans for common privacy patterns, runs the tests and compares regenerated diagrams and reports with the bundled files. It then creates a ZIP and checksum.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/pruefen.py CompareCheck
~~~
