
import pandas as pd


def load_file(file):
    # get the path name and make it lowercase (so .CSV counts as .csv)
    #
    # try:
    #     if it ends in .csv -> read as csv
    #     else if it ends in .xlsx -> read as excel (first sheet)
    #     else -> raise a clear message: unsupported file type, list what we accept
    # except the file is empty:
    #     raise a clear message: the file is empty
    #
    # return the table
    path_name = file.lower()

    try:
        if path_name.endswith(".csv"):
            table = pd.read_csv(file)
        elif path_name.endswith(".xlsx"):
            table = pd.read_excel(file)
        else:
            raise ValueError(f"The file {file} is an unsupported file type. Please upload a .csv or .xlsx file.")
    except pd.errors.EmptyDataError:
        raise ValueError(f"The file {file} is empty.")
    
    return table 

