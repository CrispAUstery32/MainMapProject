import sqlite3, pandas as pd, geopandas as gpd
a = []

def norm(s):
    s = (s or "").upper() #prevent errors from empty values
    s = "".join(c for c in s if c.isalnum() or c == " ")
    return " ".join(s.split())

def contains_numbes(text):
    char_list = "0","1","2","3","4","5","6","7","8","9"
    for i in range(0, len(char_list)):
        if text[0] == char_list[i]:
            return True  # Found one! Stop looking and return True
    return False         # Searched everything and found nothing
    

def GeoCode(StudentInfo):
    #AddrassData = pd.DataFrame(StudentInfo)[["Student ID", "Street Address", "City", "State", "ZIP Code"]].copy() # Makes a copy of the usefull parts of the StudentInfo 2d array
    #AddrassData.set_index("Student ID", inplace=True)#Remuves the Index at columb 0
    x = 0
    if "Latitude" not in StudentInfo: #adds Latitude and Longitude to StudentInfo
        StudentInfo.update({"Latitude" : [], "Longitude" : []})
    db = sqlite3.connect("berks_PA.db") #opens the database
    db.row_factory = sqlite3.Row   # lets you access columns by name

    for i in range(len(StudentInfo["Student ID"])): 
        if(contains_numbes(StudentInfo["Street Address"][i])):
            
            cords = _geocode_merged(StudentInfo["Street Address"][i], StudentInfo["ZIP"][i], db)
        else:
            print("error")
            #cords = _geocode_merged(StudentInfo["House Number"][i],StudentInfo["Street Address"][i], StudentInfo["ZIP Code"][i], db)
            cords = [None, None]
        print(f"Student ID: {StudentInfo["Student ID"][i]} Cords: {cords}")
        if not (cords[0] == None):
            x += 1
        StudentInfo["Latitude"].append(cords[0])
        StudentInfo["Longitude"].append(cords[1])
    return StudentInfo

def compareArrays(array1, array2):
    correctData = 0
    for x in range(len(array1["Student ID"])):
        for y in range(len(array2["Student ID"])):
            print(f"{x}, {y}")
            print(f"{len(array1)}, {len(array2)}")
            if(array1["Student ID"][x] == array2["Student ID"][y]):
                print(f"Array 1: {array1["Latitude"]}, {array1["Longitude"]}")
                print(f"Array 2: {array2["Latitude"]}, {array2["Longitude"]}")
                if((array1["Latitude"] == array2["Latitude"]) and (array1["Longitude"] == array2["Longitude"])):
                    correctData += 1
    
    
    return ["correct data", f"{correctData}","Max data", f"{len(array1["Student ID"])}"]
                
def _geocode_merged(address, zip_, db):
    parts = norm(address).split(" ", 1)
    if len(parts) != 2:
        return None
    
    num, street = parts
    row = db.execute(
        "SELECT lat, lon FROM addr WHERE zip=? AND street=? AND num=? LIMIT 1",
        (zip_, street, num)).fetchone()
    return [row["lat"], row["lon"]]if row else [None, None]

    
    
def _geocode_separate(num, street, zip_, db):
    num, street = norm(num), norm(street)
    row = db.execute(
        "SELECT lat, lon FROM addr WHERE zip=? AND street=? AND num=? LIMIT 1",
        (zip_, street, num)).fetchone()
    return (row["lat"], row["lon"]) if row else None


