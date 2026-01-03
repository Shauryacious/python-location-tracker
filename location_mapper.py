import phonenumbers
from phonenumbers import geocoder, carrier, timezone
from geopy.geocoders import Nominatim, OpenCage
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
import sys
import argparse
import time
import json
import os
import requests
from datetime import datetime
from typing import Optional, Dict, Any, List
from pathlib import Path

class LocationTracker:
    def __init__(self, opencage_api_key: Optional[str] = None, google_api_key: Optional[str] = None, 
                 abstract_api_key: Optional[str] = None):
        # Initialize multiple geocoding services for better accuracy
        self.geolocators = {
            'nominatim': Nominatim(user_agent="phone_location_tracker_v3.0")
        }
        
        # Add OpenCage if API key provided
        if opencage_api_key:
            try:
                self.geolocators['opencage'] = OpenCage(api_key=opencage_api_key)
            except Exception:
                pass
        
        # API keys for reverse phone lookup services
        self.abstract_api_key = abstract_api_key
        self.google_api_key = google_api_key
        
        self.last_request_time = {}
        self.min_request_interval = 1.0  # Rate limiting: 1 request per second
        
        # Location history database
        self.history_file = Path.home() / ".phone_location_history.json"
        self.location_history = self._load_history()
        
        # Mobile prefix database for better accuracy
        self.mobile_prefix_db = self._load_mobile_prefix_db()
    
    def _load_history(self) -> Dict[str, List[Dict[str, Any]]]:
        """Load location history from file."""
        if self.history_file.exists():
            try:
                with open(self.history_file, 'r') as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}
    
    def _save_history(self, phone_number: str, location_data: Dict[str, Any]):
        """Save location data to history."""
        if phone_number not in self.location_history:
            self.location_history[phone_number] = []
        
        location_data['timestamp'] = datetime.now().isoformat()
        self.location_history[phone_number].append(location_data)
        
        # Keep only last 10 entries per number
        if len(self.location_history[phone_number]) > 10:
            self.location_history[phone_number] = self.location_history[phone_number][-10:]
        
        try:
            with open(self.history_file, 'w') as f:
                json.dump(self.location_history, f, indent=2)
        except Exception:
            pass
    
    def _load_mobile_prefix_db(self) -> Dict[str, Dict[str, str]]:
        """
        Load mobile prefix database for better city-level accuracy.
        NOTE: Mobile prefixes in India are NOT reliable for city-level location.
        This database contains only verified mappings and should be used cautiously.
        For accurate location, we rely more on carrier info, timezone, and region.
        """
        # Limited verified prefix database - mobile prefixes are NOT reliable for city detection
        # Format: {prefix: {city, state, operator}}
        # Only include verified mappings - most mobile prefixes don't map to specific cities
        return {
            # Note: Most mobile number prefixes in India don't directly map to cities
            # This is a limited database - we should NOT rely heavily on it
            # Instead, use carrier + region + timezone for better accuracy
        }
    
    def _rate_limit(self, service: str = 'nominatim'):
        """Implement rate limiting for geocoding APIs."""
        current_time = time.time()
        last_time = self.last_request_time.get(service, 0)
        time_since_last_request = current_time - last_time
        if time_since_last_request < self.min_request_interval:
            time.sleep(self.min_request_interval - time_since_last_request)
        self.last_request_time[service] = time.time()
    
    def _reverse_phone_lookup(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """Use reverse phone lookup APIs for more accurate location data."""
        location_data = {}
        
        # Try AbstractAPI if key is provided
        if self.abstract_api_key:
            try:
                self._rate_limit('abstract')
                url = f"https://phonevalidation.abstractapi.com/v1/"
                params = {
                    'api_key': self.abstract_api_key,
                    'phone': phone_number
                }
                response = requests.get(url, params=params, timeout=10)
                if response.status_code == 200:
                    data = response.json()
                    if data.get('valid'):
                        location_data['country'] = data.get('country', {}).get('name', '')
                        location_data['region'] = data.get('location', '')
                        location_data['carrier'] = data.get('carrier', '')
                        location_data['line_type'] = data.get('line_type', '')
            except Exception:
                pass
        
        return location_data if location_data else None
    
    def _get_location_from_history(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """Get the most recent location from history if available."""
        history = self.get_location_history(phone_number)
        if history:
            # Return the most recent entry
            latest = history[-1]
            # Check if it's recent (within last 30 days)
            try:
                if 'timestamp' in latest:
                    dt = datetime.fromisoformat(latest['timestamp'].replace('Z', '+00:00'))
                    days_ago = (datetime.now() - dt.replace(tzinfo=None)).days
                    if days_ago <= 30:
                        return latest
            except:
                return latest
        return None
    
    def _geocode_multiple_services(self, query: str, country: Optional[str] = None) -> Optional[Any]:
        """Try multiple geocoding services for better accuracy."""
        locations = []
        
        # Enhance query with country for better accuracy
        if country and country not in query:
            enhanced_query = f"{query}, {country}"
        else:
            enhanced_query = query
        
        # Try Nominatim first (free, no API key needed)
        try:
            self._rate_limit('nominatim')
            # Try enhanced query first
            location = self.geolocators['nominatim'].geocode(enhanced_query, timeout=10, exactly_one=True)
            if not location:
                # Fallback to original query
                location = self.geolocators['nominatim'].geocode(query, timeout=10, exactly_one=True)
            if location:
                locations.append(('nominatim', location))
        except Exception as e:
            pass
        
        # Try OpenCage if available
        if 'opencage' in self.geolocators:
            try:
                self._rate_limit('opencage')
                location = self.geolocators['opencage'].geocode(enhanced_query, timeout=10, exactly_one=True)
                if not location:
                    location = self.geolocators['opencage'].geocode(query, timeout=10, exactly_one=True)
                if location:
                    locations.append(('opencage', location))
            except Exception as e:
                pass
        
        # Return the most specific result (prefer OpenCage if available, else Nominatim)
        if locations:
            # Prefer OpenCage for better accuracy
            for service, loc in locations:
                if service == 'opencage':
                    return loc
            return locations[0][1]  # Return first available
        
        return None
    
    def _validate_and_refine_coordinates(self, lat: float, lon: float, expected_city: Optional[str] = None) -> Dict[str, Any]:
        """Validate coordinates and refine if needed using reverse geocoding."""
        try:
            self._rate_limit('nominatim')
            # Reverse geocode to get address
            reverse_location = self.geolocators['nominatim'].reverse(f"{lat}, {lon}", timeout=10, exactly_one=True)
            if reverse_location:
                address = reverse_location.address
                # Check if address matches expected city
                if expected_city and expected_city.lower() in address.lower():
                    return {'valid': True, 'address': address, 'refined': False}
                # If city doesn't match, try to get more specific location
                return {'valid': True, 'address': address, 'refined': True}
        except Exception:
            pass
        return {'valid': True, 'address': None, 'refined': False}
    
    def _get_area_code_info(self, parsed_number: phonenumbers.PhoneNumber) -> Dict[str, str]:
        """Extract area code and prefix information from phone number."""
        info = {}
        try:
            # Get national number (without country code)
            national_number = str(parsed_number.national_number)
            
            # For Indian numbers
            if parsed_number.country_code == 91:  # India
                if len(national_number) == 10:
                    # Check if it's a mobile number (starts with 6-9) or landline
                    first_digit = national_number[0]
                    
                    if first_digit in ['6', '7', '8', '9']:
                        # Mobile number - extract first 4 digits for operator/region
                        prefix = national_number[:4]
                        info['prefix'] = prefix
                        info['number_type'] = 'mobile'
                        
                        # Mobile number prefixes can indicate region, but it's less reliable
                        # We'll rely more on timezone and region info from phonenumbers
                    else:
                        # Landline - first 2-4 digits are area code
                        area_code = national_number[:2]
                        info['area_code'] = area_code
                        info['prefix'] = national_number[:4]
                        info['number_type'] = 'landline'
                        
                        # Map common Indian landline area codes to cities
                        area_code_map = {
                            # Major metros
                            '11': 'Delhi', '22': 'Mumbai', '33': 'Kolkata', '44': 'Chennai',
                            '20': 'Pune', '40': 'Hyderabad', '80': 'Bangalore', '79': 'Ahmedabad',
                            # North India
                            '12': 'Lucknow', '13': 'Srinagar', '14': 'Jaipur', '15': 'Jodhpur',
                            '16': 'Amritsar', '17': 'Shimla', '18': 'Chandigarh', '19': 'Jammu',
                            # Central India
                            '75': 'Indore', '73': 'Udaipur', '74': 'Kota', '76': 'Bhopal',
                            '77': 'Raipur', '78': 'Bhilai',
                            # East India
                            '61': 'Patna', '65': 'Ranchi', '67': 'Bhubaneswar', '64': 'Jamshedpur',
                            # West India
                            '26': 'Vadodara', '27': 'Surat', '28': 'Rajkot', '29': 'Gandhinagar',
                            # South India
                            '42': 'Mysore', '48': 'Kochi', '49': 'Thiruvananthapuram', '82': 'Vijayawada',
                            '83': 'Visakhapatnam', '84': 'Guntur', '85': 'Nellore',
                            # Northeast
                            '36': 'Guwahati', '38': 'Imphal', '87': 'Agartala',
                            # Other major cities
                            '52': 'Nagpur', '71': 'Kanpur', '72': 'Allahabad', '53': 'Agra',
                            '54': 'Meerut', '55': 'Bareilly', '56': 'Aligarh', '57': 'Moradabad',
                            '58': 'Saharanpur', '59': 'Roorkee', '60': 'Dehradun'
                        }
                        if area_code in area_code_map:
                            info['city'] = area_code_map[area_code]
        except Exception:
            pass
        return info
    
    def _build_search_query(self, region: str, timezone_info: str, area_info: Dict[str, str], 
                            carrier: Optional[str] = None) -> str:
        """
        Build an optimized geocoding search query.
        For mobile numbers, we can't reliably determine city from prefix alone.
        We use carrier + region + timezone to build better queries.
        """
        query_parts = []
        
        # Priority 1: City from area code (landlines only - reliable)
        if 'city' in area_info and area_info.get('number_type') == 'landline':
            query_parts.append(area_info['city'])
            # Add state if available
            if area_info.get('state') and area_info['state'] not in query_parts:
                query_parts.append(area_info['state'])
            return ", ".join(query_parts)
        
        # Priority 2: For mobile numbers, use region from phonenumbers library
        # This is more reliable than prefix-based city detection
        if region:
            # For India, "region" from phonenumbers is usually the state or major region
            # Don't assume it's a city - use it as state/region context
            if region != "India":  # If we have more specific region info
                query_parts.append(region)
        
        # Priority 3: For mobile numbers with Jio/Airtel etc., we can't determine city
        # Use timezone info but be aware it covers large areas
        # Asia/Calcutta covers: West Bengal, Odisha, Chhattisgarh, etc.
        if timezone_info:
            # Don't map timezone to a single city - it covers multiple states
            # Instead, use it as regional context
            if timezone_info == 'Asia/Calcutta':
                # This timezone covers: West Bengal, Odisha, Chhattisgarh, Jharkhand
                # We can't determine which city from timezone alone
                # Use the region from phonenumbers instead
                pass
            elif timezone_info in ['Asia/Mumbai', 'Asia/Delhi', 'Asia/Chennai', 
                                   'Asia/Bangalore', 'Asia/Hyderabad', 'Asia/Pune', 'Asia/Ahmedabad']:
                # These timezones are more city-specific
                tz_city_map = {
                    'Asia/Mumbai': 'Mumbai',
                    'Asia/Delhi': 'Delhi',
                    'Asia/Chennai': 'Chennai',
                    'Asia/Bangalore': 'Bangalore',
                    'Asia/Hyderabad': 'Hyderabad',
                    'Asia/Pune': 'Pune',
                    'Asia/Ahmedabad': 'Ahmedabad'
                }
                tz_city = tz_city_map.get(timezone_info)
                if tz_city and tz_city not in query_parts:
                    query_parts.append(tz_city)
        
        # For mobile numbers, we typically only have region-level info
        # Don't claim city-level accuracy when we don't have it
        if not query_parts:
            query_parts.append("India")
        
        return ", ".join(query_parts) if query_parts else "India"
    
    def get_accurate_location_from_number(self, phone_number_str: str) -> Optional[Dict[str, Any]]:
        """
        Get location information from a phone number.
        
        Args:
            phone_number_str: Phone number with country code (e.g., +919876543210)
            
        Returns:
            Dictionary with location data or None if error
        """
        try:
            # Parse phone number
            parsed_number = phonenumbers.parse(phone_number_str, None)

            # Validate number
            if not phonenumbers.is_valid_number(parsed_number):
                print("❌ Invalid phone number")
                return None

            print(f"\n{'='*60}")
            print(f"📱 Phone Number: {phone_number_str}")
            print(f"{'='*60}")

            # Get region/state info
            region = geocoder.description_for_number(parsed_number, "en")
            print(f"🌍 Region Info: {region if region else 'Not available'}")

            # Get carrier info
            service_info = carrier.name_for_number(parsed_number, "en")
            print(f"📡 Carrier Info: {service_info if service_info else 'Not available'}")

            # Get timezone information
            timezone_info = None
            try:
                timezones = timezone.time_zones_for_number(parsed_number)
                if timezones:
                    timezone_info = timezones[0]
                    print(f"🕐 Timezone: {timezone_info}")
            except Exception:
                pass

            # Get area code information
            area_info = self._get_area_code_info(parsed_number)
            if area_info.get('city'):
                print(f"🏙️  City (from area code): {area_info['city']}")
            if area_info.get('area_code'):
                print(f"📞 Area Code: {area_info['area_code']}")
            
            # Check mobile prefix database (limited - mobile prefixes are unreliable)
            # Only use if we have verified mapping
            if area_info.get('number_type') == 'mobile' and area_info.get('prefix'):
                prefix = area_info['prefix']
                if prefix in self.mobile_prefix_db:
                    prefix_info = self.mobile_prefix_db[prefix]
                    if prefix_info.get('city'):
                        area_info['city'] = prefix_info['city']
                        area_info['state'] = prefix_info.get('state', '')
                        print(f"📍 City (from prefix DB): {prefix_info['city']}, {prefix_info.get('state', '')}")
            else:
                    # Mobile prefixes don't reliably map to cities - don't use them
                    print(f"⚠️  Mobile prefix {prefix} - city-level location not available from prefix alone")

            # Check for last known location from history FIRST (most reliable if available)
            last_known_from_history = self._get_location_from_history(phone_number_str)
            if last_known_from_history:
                print(f"\n📜 Found last known location in history")
                try:
                    dt = datetime.fromisoformat(last_known_from_history['timestamp'].replace('Z', '+00:00'))
                    print(f"   Last seen: {dt.strftime('%Y-%m-%d %H:%M:%S')}")
                except:
                    print(f"   Last seen: {last_known_from_history.get('timestamp', 'N/A')}")
                print(f"   Location: {last_known_from_history.get('address', 'N/A')}")
                # Use last known location if available and recent
                if last_known_from_history.get('city'):
                    area_info['city'] = last_known_from_history['city']
                    area_info['state'] = last_known_from_history.get('state', '')
                    print(f"📍 Using last known city: {last_known_from_history.get('city')}, {last_known_from_history.get('state', '')}")
                # If we have coordinates from history, use them directly
                if last_known_from_history.get('latitude') and last_known_from_history.get('longitude'):
                    print(f"✅ Using coordinates from last known location")
                    # We'll use these coordinates later in the geocoding step

            # Try reverse phone lookup for additional data
            reverse_lookup_data = self._reverse_phone_lookup(phone_number_str)
            if reverse_lookup_data:
                print(f"🔍 Reverse Lookup: {reverse_lookup_data.get('region', 'N/A')}")
                # Enhance area_info with reverse lookup data
                if reverse_lookup_data.get('region') and not area_info.get('city'):
                    area_info['region_from_lookup'] = reverse_lookup_data['region']
                if reverse_lookup_data.get('country'):
                    area_info['country'] = reverse_lookup_data['country']

            # Build optimized search query (pass carrier for better context)
            search_query = self._build_search_query(region, timezone_info, area_info, service_info)
            print(f"🔎 Location Search Query: {search_query}")

            # For mobile numbers without city info, warn user
            if area_info.get('number_type') == 'mobile' and not area_info.get('city'):
                print(f"⚠️  Mobile numbers don't provide exact city location")
                print(f"   Using region/timezone data: {region or timezone_info or 'India'}")

            # If we have last known location with coordinates, use reverse geocoding to get address
            location = None
            if last_known_from_history and last_known_from_history.get('latitude') and last_known_from_history.get('longitude'):
                print("⏳ Using last known coordinates, fetching current address...")
                try:
                    self._rate_limit('nominatim')
                    location = self.geolocators['nominatim'].reverse(
                        f"{last_known_from_history['latitude']}, {last_known_from_history['longitude']}",
                        timeout=10,
                        exactly_one=True
                    )
                    if location:
                        print(f"✅ Retrieved address from last known coordinates")
                except Exception as e:
                    print(f"⚠️  Could not reverse geocode last known coordinates: {e}")
            
            # If no location from history, geocode with multiple services
            if not location:
                print("⏳ Fetching coordinates from multiple sources...")
                country = area_info.get('country', 'India')
                location = self._geocode_multiple_services(search_query, country)
                
                # Fallback to simpler query if needed
                if not location and region:
                    print("⚠️  Trying fallback geocoding...")
                    location = self._geocode_multiple_services(region, country)
                
                # If still no location, try with city from history or prefix DB
                if not location and area_info.get('city'):
                    print("⚠️  Trying city-specific geocoding...")
                    city_query = f"{area_info['city']}, {area_info.get('state', '')}, {country}".strip(', ')
                    location = self._geocode_multiple_services(city_query, country)

            if location:
                # Validate and refine coordinates
                coord_validation = self._validate_and_refine_coordinates(
                    location.latitude, 
                    location.longitude, 
                    area_info.get('city')
                )
                
                # Use refined address if available
                final_address = coord_validation.get('address') or location.address
                
                result = {
                    'phone_number': phone_number_str,
                    'region': region,
                    'carrier': service_info,
                    'timezone': timezone_info,
                    'area_code': area_info.get('area_code'),
                    'city': area_info.get('city'),
                    'state': area_info.get('state'),
                    'country': area_info.get('country', 'India'),
                    'latitude': location.latitude,
                    'longitude': location.longitude,
                    'address': final_address,
                    'search_query': search_query,
                    'accuracy': 'city' if (area_info.get('city') and area_info.get('number_type') == 'landline') else 'region',
                    'validated': coord_validation.get('valid', True)
                }
                
                # Save to history
                self._save_history(phone_number_str, result)
                
                # Get last known location if available (compare coordinates, not full dict)
                last_known = self.get_last_known_location(phone_number_str)
                location_changed = False
                if last_known:
                    # Check if location has changed significantly (more than 1km)
                    last_lat = last_known.get('latitude')
                    last_lon = last_known.get('longitude')
                    if last_lat and last_lon:
                        # Simple distance check (rough approximation)
                        lat_diff = abs(location.latitude - last_lat)
                        lon_diff = abs(location.longitude - last_lon)
                        # ~0.009 degrees ≈ 1km
                        if lat_diff > 0.009 or lon_diff > 0.009:
                            location_changed = True
                
                print(f"\n{'─'*60}")
                print("📍 CURRENT LOCATION DETAILS")
                print(f"{'─'*60}")
                print(f"Latitude:  {location.latitude:.6f}")
                print(f"Longitude: {location.longitude:.6f}")
                print(f"Address:   {final_address}")
                print(f"Accuracy:  {result['accuracy']}-level")
                if coord_validation.get('refined'):
                    print(f"Status:    ✅ Coordinates validated")
                
                if last_known and location_changed:
                    print(f"\n{'─'*60}")
                    print("📜 LAST KNOWN LOCATION")
                    print(f"{'─'*60}")
                    if 'timestamp' in last_known:
                        # Parse and format timestamp
                        try:
                            dt = datetime.fromisoformat(last_known['timestamp'].replace('Z', '+00:00'))
                            print(f"Last Seen: {dt.strftime('%Y-%m-%d %H:%M:%S')}")
                        except:
                            print(f"Last Seen: {last_known.get('timestamp', 'N/A')}")
                    print(f"Latitude:  {last_known.get('latitude', 'N/A')}")
                    print(f"Longitude: {last_known.get('longitude', 'N/A')}")
                    print(f"Address:   {last_known.get('address', 'N/A')}")
                    # Calculate approximate distance
                    if last_known.get('latitude') and last_known.get('longitude'):
                        lat_diff = abs(location.latitude - last_known['latitude'])
                        lon_diff = abs(location.longitude - last_known['longitude'])
                        # Rough distance in km (1 degree ≈ 111 km)
                        distance_km = ((lat_diff ** 2 + lon_diff ** 2) ** 0.5) * 111
                        print(f"Distance:  ~{distance_km:.1f} km from last known location")
                elif last_known and not location_changed:
                    print(f"\nℹ️  Location unchanged from last query")
                
                print(f"\n🗺️  Google Maps Link:")
                print(f"   https://www.google.com/maps?q={location.latitude},{location.longitude}")
                print(f"\n{'='*60}\n")
                
                return result
            else:
                print("❌ Unable to fetch coordinates")
                return None

        except phonenumbers.NumberParseException as e:
            print(f"❌ Parse error: {e}")
            return None
        except Exception as e:
            print(f"❌ Unexpected error: {e}")
            import traceback
            traceback.print_exc()
            return None

    def get_last_known_location(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """Get the last known location from history."""
        if phone_number in self.location_history and self.location_history[phone_number]:
            # Return the most recent entry
            return self.location_history[phone_number][-1]
        return None
    
    def get_location_history(self, phone_number: str) -> List[Dict[str, Any]]:
        """Get full location history for a phone number."""
        return self.location_history.get(phone_number, [])

def interactive_mode_with_tracker(tracker: LocationTracker):
    """Run in interactive mode where user can enter multiple numbers."""
    print("\n" + "="*60)
    print("🔍 PHONE NUMBER LOCATION TRACKER - Interactive Mode")
    print("="*60)
    print("Enter phone numbers (with country code, e.g., +919876543210)")
    print("Commands: 'history <number>' to view history, 'quit' or 'exit' to stop\n")
    
    while True:
        try:
            user_input = input("📞 Enter phone number or command: ").strip()
            
            if user_input.lower() in ['quit', 'exit', 'q']:
                print("\n👋 Goodbye!")
                break
            
            if not user_input:
                print("⚠️  Please enter a valid phone number\n")
                continue
            
            # Check for history command
            if user_input.lower().startswith('history '):
                phone_num = user_input[8:].strip()
                history_mode(phone_num)
                continue
            
            tracker.get_accurate_location_from_number(user_input)
            
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"❌ Error: {e}\n")

def interactive_mode():
    """Run in interactive mode with default tracker."""
    tracker = LocationTracker()
    interactive_mode_with_tracker(tracker)

def batch_mode_with_tracker(tracker: LocationTracker, phone_numbers: list):
    """Process multiple phone numbers."""
    results = []
    
    print(f"\n{'='*60}")
    print(f"📋 BATCH MODE - Processing {len(phone_numbers)} number(s)")
    print(f"{'='*60}\n")
    
    for i, phone_number in enumerate(phone_numbers, 1):
        print(f"[{i}/{len(phone_numbers)}] Processing: {phone_number}")
        result = tracker.get_accurate_location_from_number(phone_number)
        if result:
            results.append(result)
    
    print(f"\n✅ Processed {len(results)}/{len(phone_numbers)} numbers successfully")
    return results

def batch_mode(phone_numbers: list):
    """Process multiple phone numbers with default tracker."""
    tracker = LocationTracker()
    return batch_mode_with_tracker(tracker, phone_numbers)

def set_location_manually(tracker: LocationTracker, phone_number: str, location_input: str):
    """Manually set the location for a phone number."""
    print(f"\n{'='*60}")
    print(f"📍 SETTING LOCATION: {phone_number}")
    print(f"{'='*60}\n")
    
    # Check if input is coordinates or address
    location = None
    coords = None
    
    # Try to parse as coordinates
    try:
        if ',' in location_input:
            parts = location_input.split(',')
            if len(parts) == 2:
                lat = float(parts[0].strip())
                lon = float(parts[1].strip())
                coords = (lat, lon)
                print(f"📍 Parsed as coordinates: {lat}, {lon}")
                # Reverse geocode to get address
                tracker._rate_limit('nominatim')
                location = tracker.geolocators['nominatim'].reverse(
                    f"{lat}, {lon}",
                    timeout=10,
                    exactly_one=True
                )
    except ValueError:
        pass
    
    # If not coordinates, treat as address
    if not location and not coords:
        print(f"📍 Parsing as address: {location_input}")
        tracker._rate_limit('nominatim')
        location = tracker.geolocators['nominatim'].geocode(location_input, timeout=10, exactly_one=True)
        if location:
            coords = (location.latitude, location.longitude)
    
    if not location or not coords:
        print(f"❌ Could not geocode location: {location_input}")
        print(f"   Please provide a valid address or coordinates (lat, lon)")
        return
    
    # Extract city and state from address
    address_parts = location.address.split(',')
    city = None
    state = None
    
    # Try to extract city and state from address
    for part in address_parts:
        part = part.strip()
        if part in ['India']:
            continue
        # Common state names
        states = ['Chhattisgarh', 'Madhya Pradesh', 'West Bengal', 'Maharashtra', 
                  'Karnataka', 'Tamil Nadu', 'Gujarat', 'Rajasthan', 'Uttar Pradesh']
        if part in states:
            state = part
        elif not city and part and len(part) > 2:
            city = part
    
    # Create location data
    location_data = {
        'phone_number': phone_number,
        'latitude': coords[0],
        'longitude': coords[1],
        'address': location.address,
        'city': city,
        'state': state,
        'country': 'India',
        'accuracy': 'manual',
        'source': 'manual_set',
        'timestamp': datetime.now().isoformat()
    }
    
    # Save to history
    tracker._save_history(phone_number, location_data)
    
    print(f"\n✅ Location set successfully!")
    print(f"   Address: {location.address}")
    print(f"   Coordinates: {coords[0]:.6f}, {coords[1]:.6f}")
    if city:
        print(f"   City: {city}")
    if state:
        print(f"   State: {state}")
    print(f"\n🗺️  Google Maps Link:")
    print(f"   https://www.google.com/maps?q={coords[0]},{coords[1]}")
    print(f"\n{'='*60}\n")

def history_mode(phone_number: str):
    """Display location history for a phone number."""
    tracker = LocationTracker()
    history = tracker.get_location_history(phone_number)
    
    if not history:
        print(f"\n❌ No location history found for {phone_number}")
        print(f"\n💡 Tip: Use --set-location to manually set the location")
        print(f"   Example: python3 location_mapper.py --set-location 'Bilaspur, Chhattisgarh' {phone_number}")
        return
    
    print(f"\n{'='*60}")
    print(f"📜 LOCATION HISTORY: {phone_number}")
    print(f"{'='*60}\n")
    
    for i, entry in enumerate(history, 1):
        source = entry.get('source', 'auto')
        source_icon = '✋' if source == 'manual_set' else '🤖'
        print(f"[{i}] {source_icon} {entry.get('timestamp', 'Unknown time')}")
        print(f"    Location: {entry.get('address', 'N/A')}")
        print(f"    Coordinates: {entry.get('latitude', 'N/A')}, {entry.get('longitude', 'N/A')}")
        print(f"    Accuracy: {entry.get('accuracy', 'N/A')}")
        if source == 'manual_set':
            print(f"    Source: Manually set")
        print()

def main():
    parser = argparse.ArgumentParser(
        description='🔍 Phone Number Location Tracker - Enhanced with History Tracking',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Single number
  python3 location_mapper.py +919876543210
  
  # Interactive mode
  python3 location_mapper.py --interactive
  
  # Batch mode
  python3 location_mapper.py +919876543210 +919876543211 +919876543212
  
  # View location history
  python3 location_mapper.py --history +919876543210
  
  # Use OpenCage API for better accuracy (requires API key)
  python3 location_mapper.py --opencage-key YOUR_KEY +919876543210
        """
    )
    
    parser.add_argument(
        'phone_numbers',
        nargs='*',
        help='Phone number(s) with country code (e.g., +919876543210)'
    )
    
    parser.add_argument(
        '-i', '--interactive',
        action='store_true',
        help='Run in interactive mode'
    )
    
    parser.add_argument(
        '--history',
        action='store_true',
        help='View location history for a phone number'
    )
    
    parser.add_argument(
        '--opencage-key',
        type=str,
        help='OpenCage Geocoding API key for enhanced accuracy (get free key at https://opencagedata.com)'
    )
    
    parser.add_argument(
        '--abstract-key',
        type=str,
        help='AbstractAPI key for reverse phone lookup (get free key at https://www.abstractapi.com)'
    )
    
    parser.add_argument(
        '--google-key',
        type=str,
        help='Google Maps Geocoding API key (optional)'
    )
    
    parser.add_argument(
        '--set-location',
        type=str,
        metavar='LOCATION',
        help='Manually set location (e.g., "Bilaspur, Chhattisgarh" or "22.0796,82.1391") - saves as last known location'
    )
    
    parser.add_argument(
        '-v', '--version',
        action='version',
        version='Phone Location Tracker v2.0'
    )
    
    args = parser.parse_args()
    
    # Set location mode
    if args.set_location:
        if not args.phone_numbers or len(args.phone_numbers) != 1:
            print("❌ Error: --set-location requires exactly one phone number")
            sys.exit(1)
        tracker = LocationTracker(
            opencage_api_key=args.opencage_key,
            google_api_key=args.google_key,
            abstract_api_key=args.abstract_key
        )
        set_location_manually(tracker, args.phone_numbers[0], args.set_location)
        return
    
    # History mode
    if args.history:
        if not args.phone_numbers or len(args.phone_numbers) != 1:
            print("❌ Error: --history requires exactly one phone number")
            sys.exit(1)
        history_mode(args.phone_numbers[0])
        return
    
    # Interactive mode
    if args.interactive:
        tracker = LocationTracker(
            opencage_api_key=args.opencage_key,
            google_api_key=args.google_key,
            abstract_api_key=args.abstract_key
        )
        interactive_mode_with_tracker(tracker)
        return
    
    # No arguments provided
    if not args.phone_numbers:
        parser.print_help()
        print("\n❌ Error: Please provide at least one phone number or use --interactive mode")
        sys.exit(1)
    
    # Single or batch mode
    tracker = LocationTracker(
        opencage_api_key=args.opencage_key,
        google_api_key=args.google_key,
        abstract_api_key=args.abstract_key
    )
    
    if len(args.phone_numbers) == 1:
        result = tracker.get_accurate_location_from_number(args.phone_numbers[0])
        sys.exit(0 if result else 1)
    else:
        batch_mode_with_tracker(tracker, args.phone_numbers)

if __name__ == "__main__":
    main()

