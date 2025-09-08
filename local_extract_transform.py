# local_extract_transform.py
import os, json, requests, pandas as pd, boto3, datetime

API_KEY = "<your_openweather_api_key>"
LAT = 6.459964
LON = 7.548949
CITY = "Enugu"
BUCKET = "my-weather-enugu-<your-unique-suffix>"

url = "https://api.openweathermap.org/data/3.0/onecall"
params = {"lat":LAT,"lon":LON,"exclude":"minutely","units":"metric","appid":API_KEY}
r = requests.get(url, params=params, timeout=30)
r.raise_for_status()
data = r.json()
# Save raw
with open("raw_enugu.json","w",encoding="utf-8") as f:
    json.dump(data,f,indent=2)

rows = []
cur = data.get("current",{})
if cur:
    rows.append({
        "city": CITY,
        "lat": LAT,
        "lon": LON,
        "record_type":"current",
        "date_iso": datetime.datetime.utcfromtimestamp(cur.get("dt")).isoformat()+"Z",
        "temp": cur.get("temp"),
        "temp_min": None,
        "temp_max": None,
        "humidity": cur.get("humidity"),
        "pressure": cur.get("pressure"),
        "wind_speed": cur.get("wind_speed"),
        "weather_main": cur.get("weather",[{}])[0].get("main"),
        "weather_description": cur.get("weather",[{}])[0].get("description")
    })
for d in data.get("daily",[]):
    rows.append({
        "city": CITY,
        "lat": LAT,
        "lon": LON,
        "record_type":"daily",
        "date_iso": datetime.datetime.utcfromtimestamp(d.get("dt")).isoformat()+"Z",
        "temp": d.get("temp",{}).get("day"),
        "temp_min": d.get("temp",{}).get("min"),
        "temp_max": d.get("temp",{}).get("max"),
        "humidity": d.get("humidity"),
        "pressure": d.get("pressure"),
        "wind_speed": d.get("wind_speed"),
        "weather_main": d.get("weather",[{}])[0].get("main"),
        "weather_description": d.get("weather",[{}])[0].get("description")
    })
df = pd.DataFrame(rows)
df.to_csv("enugu_transformed.csv",index=False)
print("Wrote enugu_transformed.csv locally.")
# Optional: upload to s3
# s3 = boto3.client('s3')
# s3.upload_file("enugu_transformed.csv", BUCKET, "transformed/enugu/local_test.csv")
