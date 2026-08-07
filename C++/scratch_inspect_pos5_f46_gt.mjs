import fs from "node:fs/promises";
import { Workbook } from "@oai/artifact-tool";

const csvPath = "/Users/wangyiding/CellUniverse/C++/config/Dr.Pavac's Datasets/Pos5/Human_pos5/46_24cells_pos5_5splits.csv";
const csvText = await fs.readFile(csvPath, "utf8");
const workbook = await Workbook.fromCSV(csvText, { sheetName: "Frame46GT" });
const sheet = workbook.worksheets.getItem("Frame46GT");
console.log(JSON.stringify(sheet.getUsedRange(true).values));
