# File rules (Agents 3 and 4: compare a downloaded file with the application)

Scope: `docs/scope_file_validation.md`. The comparison is code only. No value from a file goes to a model, only column names when they differ.

## Reading
- **R-F01** [code] Only `.xlsx`, `.xlsm` and `.csv` files are compared.
- **R-F02** [code] Macros are never run. A formula counts with its last saved result; without one the value is unclear.
- **R-F03** [code] A file that cannot be read (damaged, protected, too large, a web page) is Pending, never Fail.
- **R-F04** [code] The test step names the sheet when the workbook shows several. When it names no columns, all columns of the page are compared, and one that the file lacks makes the result Pending.

## Comparing values
- **R-F05** [code] Numbers are compared as numbers, without rounding: `1,250.00` equals `1250`. Another currency is a difference.
- **R-F06** [code] Text is compared letter by letter; only extra spaces are ignored. `007` is text, so a lost zero is a difference.
- **R-F07** [code] Dates are compared as dates. A date that can be read two ways is unclear until the date order is set.

## Matching rows and deciding
- **R-F08** [code] Rows are matched by the key column the step names. A key that appears twice identifies nothing, so the result is Pending.
- **R-F09** [code] The order of the rows is checked only when the step asks for it.
- **R-F10** [code] A difference is Pending, not Fail, when the model matched the column, when a missing column may be there under another name, or when no key column identifies the rows.
- **R-F11** [code] When the page states a total, the file must have that many rows. When the page shows only part of the data and no total, the result is Pending.
- **R-F12** [code] A sure difference is a Fail, any doubt is Pending, and a Pass needs at least one compared row.
- **R-F13** [code] In the list of differences, a value that would start a formula in Excel is written as text.

## Understanding the step and the page
- **R-F14** [code] The words of the step decide what is compared; the model is not asked. Without a named key, a column such as Order ID with only different values is used, and the report says so.
- **R-F15** [code] Any part of the step that the comparison does not cover, such as an unknown column or "is correct", makes the result Pending.
- **R-F16** [code] Only visible tables count, those inside frames included. With several tables, the step must name columns that only one of them has.
- **R-F17** [code] A step that clicks something needs a new download. An older file is never taken for its result, and another file name or type is Pending.
