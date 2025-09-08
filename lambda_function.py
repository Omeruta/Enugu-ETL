# lambda_function.py
import os
import json
import boto3
import urllib.request
import urllib.parse
import datetime
import io
import csv
from botocore.exceptions import ClientError

s3 = boto3.client('s3')
secrets_client = boto3.client('secretsmanager')

def get_secret(secret_name, region_name=None):
    try:
        if region_name:
            client = boto3.client('secretsmanager', region_name=region_name)
        else:
            client = secrets_client
        resp = client.get_secret_value(SecretId=secret_name)
        if 'SecretString' in resp:
            return json.loads(resp['SecretString'])
        else:
            # binary secret (unlikely here)
            return json.loads(resp['SecretBinary'])
    except ClientError as e:
        print("Error retrieving secret:", e)
        raise

def fetch_onecall(lat, lon, api_key):
    # One Call API 3.0 endpoint pattern
    base = "https://api.openweathermap.org/data/3.0/onecall"
    params = {
        "lat": str(lat),
        "lon": str(lon),
        "exclude": "minutely",   # we keep current, hourly, daily, alerts
        "units": "metric",
        "appid": api_key
    }
    url = base + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)

def iso_from_unix(ts):
    return datetime.datetime.utcfromtimestamp(ts).isoformat() + "Z"

def lambda_handler(event, context):
    # env vars (set in Lambda console)
    bucket = os.environ['S3_BUCKET']
    secret_name = os.environ['SECRET_NAME']   # Secrets Manager entry with OPENWEATHER_API_KEY
    region = os.environ.get('AWS_REGION')    # optional
    lat = os.environ.get('LAT', '6.459964')
    lon = os.environ.get('LON', '7.548949')
    city = os.environ.get('CITY', 'Enugu')

    # get secret (expect JSON like {"OPENWEATHER_API_KEY":"xxx"})
    secret = get_secret(secret_name, region)
    api_key = secret.get('OPENWEATHER_API_KEY') if isinstance(secret, dict) else secret

    # fetch weather
    data = fetch_onecall(lat, lon, api_key)

    now_ts = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    raw_key = f"raw/{city.lower()}/{now_ts}.json"
    s3.put_object(Bucket=bucket, Key=raw_key, Body=json.dumps(data).encode('utf-8'))
    print("Wrote raw JSON to s3://%s/%s" % (bucket, raw_key))

    # transform -> CSV (rows: current + daily forecasts)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    header = ["city","lat","lon","record_type","date_iso","temp","temp_min","temp_max",
              "humidity","pressure","wind_speed","weather_main","weather_description"]
    writer.writerow(header)

    # current
    cur = data.get("current", {})
    if cur:
        weather = cur.get("weather", [{}])[0]
        writer.writerow([
            city, lat, lon, "current", iso_from_unix(cur.get("dt", 0)),
            cur.get("temp"), None, None,
            cur.get("humidity"), cur.get("pressure"), cur.get("wind_speed"),
            weather.get("main"), weather.get("description")
        ])

    # daily forecasts
    for d in data.get("daily", []):
        weather = d.get("weather", [{}])[0]
        temp = d.get("temp", {})
        writer.writerow([
            city, lat, lon, "daily", iso_from_unix(d.get("dt", 0)),
            temp.get("day"), temp.get("min"), temp.get("max"),
            d.get("humidity"), d.get("pressure"), d.get("wind_speed"),
            weather.get("main"), weather.get("description")
        ])

    csv_key = f"transformed/{city.lower()}/{now_ts}.csv"
    s3.put_object(Bucket=bucket, Key=csv_key, Body=buffer.getvalue().encode('utf-8'))
    print("Wrote CSV to s3://%s/%s" % (bucket, csv_key))

    return {
        "statusCode": 200,
        "body": json.dumps({"raw": raw_key, "csv": csv_key})
    }
