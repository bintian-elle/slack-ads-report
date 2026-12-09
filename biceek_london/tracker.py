"""Plan value-only updates to the existing London Tracker template."""
from datetime import date, timedelta

HEADERS = ["Date", "Day of week", "Total Spend", "Spend", "Impressions", "Clicks",
           "ROAS", "Spend", "Impressions", "Clicks", "ROAS"]
SHEETS_EPOCH = date(1899, 12, 30)
DECIMALS = {
    2: ("CURRENCY", '"$"#,##0.00'),
    3: ("CURRENCY", '"$"#,##0.00'),
    6: ("NUMBER", '0.00"x"'),
    7: ("CURRENCY", '"$"#,##0.00'),
    10: ("NUMBER", '0.00"x"'),
}


def tracker_updates(grid, rows):
    if len(grid) < 4 or grid[1] != HEADERS or grid[0][3].strip() != "Google" or grid[0][7] != "Meta":
        raise ValueError("Unexpected London tracker headers")
    data = {date.fromisoformat(row[0]): row for row in rows}
    requests, checks = [], {}
    dates = set()
    month_start = 3
    empty_formats = []

    def write(row, col, val, formula=False):
        key = "formulaValue" if formula else "numberValue"
        cell = {} if val is None else {"userEnteredValue": {key: val if formula else float(val)}}
        requests.append({"updateCells": {"start": {"sheetId": 0, "rowIndex": row-1, "columnIndex": col},
                                         "rows": [{"values": [cell]}], "fields": "userEnteredValue"}})
        checks[row, col] = val if formula or val is None else float(val)

    def formula(row, col, expression):
        existing = grid[row-1]
        if col >= len(existing) or existing[col] in ("", None):
            write(row, col, expression, formula=True)

    for index, columns in enumerate(grid[2:], start=3):
        if not columns:
            continue
        if columns[0] == "" and len(columns) > 1 and columns[1] == "Monthly Total":
            if index == month_start:
                raise ValueError("London monthly total has no date rows")
            ranges = {letter: f"{letter}{month_start}:{letter}{index-1}" for letter in "CDEFGHIJK"}
            for col, letter in enumerate("CDEFGHIJK", start=2):
                span = ranges[letter]
                if letter in "GK":
                    spend = ranges["D" if letter == "G" else "H"]
                    expression = (f'=IF(OR(SUM({spend})=0,COUNTIFS({spend},">0",{span},"")>0),'
                                  f'"",SUMPRODUCT({spend},{span})/SUM({spend}))')
                else:
                    expression = f'=IF(COUNT({span})=0,"",SUM({span}))'
                formula(index, col, expression)
            month_start = index + 1
            continue
        serial = columns[0]
        if type(serial) not in (float, int) or int(serial) != serial:
            raise ValueError("Expected a spreadsheet date in London tracker")
        day = SHEETS_EPOCH + timedelta(days=int(serial))
        if day in dates:
            raise ValueError("Duplicate date in London tracker")
        dates.add(day)
        formula(index, 2, f'=IF(COUNT(D{index},H{index})=0,"",SUM(D{index},H{index}))')
        if day in data:
            row = data[day]
            values = [row[1], row[2], row[3], row[10], row[4], row[5], row[6], row[11]]
            for col, value in enumerate(values, start=3):
                current = columns[col] if col < len(columns) else ""
                if isinstance(current, str) and current.startswith("="):
                    raise ValueError("Unexpected formula in London tracker source data column")
                if current != ("" if value is None else float(value)):
                    write(index, col, value)
    if not set(data) <= dates:
        raise ValueError("Missing dates in London tracker template")
    # Number formats are applied on initial population only. Other style fields are untouched.
    if all(len(row) <= 2 for row in grid[2:] if row):
        for col, (kind, pattern) in DECIMALS.items():
            empty_formats.append({"repeatCell": {
                "range": {"sheetId": 0, "startRowIndex": 2, "endRowIndex": len(grid),
                          "startColumnIndex": col, "endColumnIndex": col+1},
                "cell": {"userEnteredFormat": {"numberFormat": {"type": kind, "pattern": pattern}}},
                "fields": "userEnteredFormat.numberFormat",
            }})
    return empty_formats + requests, checks
