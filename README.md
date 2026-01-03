# 📍 Phone Number Location Tracker

[![Python](https://img.shields.io/badge/Python-3.6+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An enhanced CLI tool for tracking approximate location information from phone numbers using multiple geocoding services, location history tracking, and advanced phone number analysis.

## ⚠️ Educational Purpose Only

This tool is created for educational purposes. Phone number location tracking has limitations and should be used responsibly and ethically. Always respect privacy laws and obtain proper consent.

## ⚠️ Educational Purpose Only

This tool is created for educational purposes. Phone number location tracking has limitations and should be used responsibly and ethically. Always respect privacy laws and obtain proper consent.

## 🚀 Installation

1. Install required dependencies:
```bash
pip3 install -r requirements.txt
```

## 📖 Usage

### Single Phone Number
```bash
python3 location_mapper.py +919876543210
```

### Interactive Mode
Run the tool in interactive mode to enter multiple phone numbers:
```bash
python3 location_mapper.py --interactive
```

### Batch Mode
Process multiple phone numbers at once:
```bash
python3 location_mapper.py +919876543210 +919876543211 +919876543212
```

### View Location History
View the last known location and location history for a phone number:
```bash
python3 location_mapper.py --history +919876543210
```

### Manually Set Location (Correct Wrong Location)
If the automatic location detection is wrong, you can manually set the correct location:
```bash
# Set by address
python3 location_mapper.py --set-location "Bilaspur, Chhattisgarh" +919876543210

# Set by coordinates
python3 location_mapper.py --set-location "22.1638,82.1365" +919876543210
```
This will save the location as the "last known location" and use it for future queries.

### Enhanced Accuracy with APIs
For better accuracy, you can use multiple APIs:

**OpenCage Geocoding API** (free tier available):
```bash
python3 location_mapper.py --opencage-key YOUR_API_KEY +919876543210
```
Get a free API key at: https://opencagedata.com

**AbstractAPI Phone Validation** (free tier available):
```bash
python3 location_mapper.py --abstract-key YOUR_API_KEY +919876543210
```
Get a free API key at: https://www.abstractapi.com

**Use Multiple APIs Together**:
```bash
python3 location_mapper.py --opencage-key KEY1 --abstract-key KEY2 +919876543210
```

### Help
```bash
python3 location_mapper.py --help
```

## 📋 Features

### Core Features
- ✅ Phone number validation
- ✅ Region/State detection
- ✅ Carrier information
- ✅ Timezone detection
- ✅ Area code analysis (for landline numbers)
- ✅ Mobile prefix database for better city-level accuracy
- ✅ Geographic coordinates (latitude/longitude)
- ✅ Google Maps link generation

### Enhanced Features (v3.0)
- ✅ **Multiple Geocoding Services**: Uses Nominatim and OpenCage for better accuracy
- ✅ **Reverse Phone Lookup**: Integrates AbstractAPI for additional location data
- ✅ **Location History Tracking**: Automatically saves and tracks location history
- ✅ **Last Known Location**: Shows previous location with distance calculation
- ✅ **Coordinate Validation**: Validates and refines coordinates using reverse geocoding
- ✅ **Mobile Prefix Database**: Enhanced city-level detection for mobile numbers
- ✅ **Data Fusion**: Combines multiple data sources for improved accuracy
- ✅ **Smart Query Building**: Builds optimized geocoding queries with country context
- ✅ **Location Change Detection**: Detects and reports location changes between queries
- ✅ **Interactive Mode**: Enhanced with history commands
- ✅ **Batch Processing**: Process multiple numbers efficiently
- ✅ **Rate Limiting**: Respects API usage policies
- ✅ **Error Handling**: Robust fallback mechanisms
- ✅ **Clean Output**: Formatted, easy-to-read results with specific addresses

## 📝 Notes

### Location Accuracy
- **Landline numbers:** City-level accuracy using area code mapping
- **Mobile numbers:** 
  - Enhanced with mobile prefix database for better city detection
  - Timezone-based regional accuracy (typically state/region level)
  - Results provide city/region level accuracy, not exact GPS coordinates
  - **Important**: Phone numbers don't provide exact real-time location - only registered region/city

### Accuracy Limitations
- Phone numbers only provide **registered location** (where the number was registered), not current location
- Mobile numbers can be ported between regions, affecting accuracy
- Results show the **city/region** associated with the number, not the device's current GPS location
- For exact real-time location, you would need:
  - Access to carrier databases (restricted to law enforcement)
  - Device GPS data (requires app installation with user consent)
  - Cell tower triangulation (requires specialized equipment and authorization)

### Location History
- Location data is automatically saved to `~/.phone_location_history.json`
- Tracks up to 10 location entries per phone number
- View history with `--history` flag
- Last known location is displayed automatically when querying

### Geocoding Services
- **Nominatim (OpenStreetMap)**: Free, no API key required (default)
- **OpenCage**: Enhanced accuracy with API key (optional, free tier available)
- **AbstractAPI**: Reverse phone lookup for additional location data (optional, free tier available)
- Rate limited to 1 request/second per service
- Automatic fallback between services
- Coordinate validation using reverse geocoding

### Technical Details
- Uses industry-standard libraries (`phonenumbers`, `geopy`)
- Implements data fusion from multiple sources
- Mobile prefix database includes major Indian cities and operators
- Privacy-focused: All data stored locally, no external tracking

## 🔧 Requirements

- Python 3.6+
- phonenumbers
- geopy
- requests

Install all dependencies:
```bash
pip3 install -r requirements.txt
```

## 🏗️ Project Structure

```
python-location-tracker/
├── location_mapper.py    # Main application file
├── requirements.txt      # Python dependencies
├── README.md            # This file
└── .gitignore          # Git ignore rules
```

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License

This project is open source and available under the [MIT License](LICENSE).

## 🙏 Acknowledgments

- Uses [phonenumbers](https://github.com/daviddrysdale/python-phonenumbers) library for phone number parsing
- Uses [geopy](https://github.com/geopy/geopy) for geocoding
- Geocoding services: [Nominatim](https://nominatim.org/), [OpenCage](https://opencagedata.com/)

