# Smart Weather Advisor REST API

Python **Flask** və pulsuz **Open-Meteo** xarici REST API (API key tələb etmir) əsasında hazırlanmış hava məlumatı və fəaliyyət analizi REST API layihəsi.

## Layihə Strukturu

```text
flask-weather-api/
├── app.py                    # Əsas Flask tətbiqi və REST API marşrutları
├── weather_service.py        # Open-Meteo inteqrasiyası, komfort balı və müqayisə məntiqi
├── requirements.txt          # Layihə asılılıqları
├── .gitignore                # Git-ə düşməməli fayllar və qovluqlar
├── postman_collection.json   # Postman v2.1 test kolleksiyası
├── tests/
│   └── test_app.py           # Mock-lu avtomatlaşdırılmış pytest testləri
└── README.md
```

## Quraşdırma və İşə Salma

1. Repozitoriyanı klonlayın və qovluğa keçin:
   ```powershell
   git clone https://github.com/L1-Al1/flask-weather-api.git
   cd flask-weather-api
   ```

2. Virtual mühit yaradın və aktivləşdirin:
   ```powershell
   py -3 -m venv venv
   .\venv\Scripts\activate
   ```

3. Asılılıqları quraşdırın:
   ```powershell
   pip install -r requirements.txt
   ```

4. Tətbiqi işə salın:
   ```powershell
   python app.py
   ```
   Server standart olaraq `http://127.0.0.1:5000` ünvanında işləyəcək.

## API Endpoint Spesifikasiyası

| HTTP Metodu | Endpoint | Təsvir | Status Kodları |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Servisin statusu və endpoint siyahısı | `200 OK` |
| `GET` | `/api/weather/<city>` | Open-Meteo-dan şəhərin cari hava məlumatını gətirir | `200 OK`, `400`, `404`, `502` |
| `POST` | `/api/weather/analyze` | 24 saatlıq proqnozu emal edir, komfort balı (0–100), geyim tövsiyəsi və ən yaxşı 3 saatlıq pəncərəni hesablayır | `200 OK`, `400`, `404`, `502` |
| `POST` | `/api/weather/compare` | 2–5 şəhərin hava vəziyyətini çəkib müqayisə edir | `200 OK`, `400`, `404`, `502` |

### Nümunə Sorğu (`POST /api/weather/analyze`)

```json
{
  "city": "Baku",
  "activity": "running"
}
```

### Nümunə Sorğu (`POST /api/weather/compare`)

```json
{
  "cities": ["Baku", "Istanbul", "London"],
  "activity": "travel"
}
```

## Avtomatik Testlər və Postman

`pytest` ilə bütün endpoint, emal məntiqi və xəta ssenarilərini yoxlayın:

```powershell
.\venv\Scripts\pytest.exe -v
```

Postman-da canlı Open-Meteo testləri üçün `postman_collection.json` faylını **Import** edin.
