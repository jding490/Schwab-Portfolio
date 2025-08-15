from flask import Flask, render_template, request, jsonify, redirect, url_for, session
import os
import base64
import requests
import hashlib
import secrets
try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    print("Warning: pandas not available, using fallback JSON processing")
    
from dotenv import load_dotenv
from loguru import logger

# Load environment variables
load_dotenv()

app = Flask(__name__)
# Use a consistent secret key for sessions to persist
app.secret_key = os.getenv("FLASK_SECRET_KEY", secrets.token_hex(32))
app.config['SESSION_TYPE'] = 'filesystem'
app.config['PERMANENT_SESSION_LIFETIME'] = 3600  # 1 hour
app.config['SESSION_COOKIE_SECURE'] = False  # Set to True in production with HTTPS
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

# Environment variables
APP_KEY = os.getenv("app_key")
APP_SECRET = os.getenv("app_secret")
REDIRECT_URI = os.getenv("redirect_uri")

class AccountsTrading:
    def __init__(self, access_token):
        self.access_token = access_token
        self.account_hash_map = {}
        self.base_url = "https://api.schwabapi.com/trader/v1"
        self.headers = {"Authorization": f"Bearer {access_token}"}
        self.get_account_number_hash_value()

    def get_account_number_hash_value(self):
        response = requests.get(
            f"{self.base_url}/accounts/accountNumbers",
            headers=self.headers
        )
        response.raise_for_status()
        
        if PANDAS_AVAILABLE:
            response_frame = pd.json_normalize(response.json())
            account_map = dict(zip(
                response_frame["accountNumber"],
                response_frame["hashValue"]
            ))
        else:
            # Fallback without pandas
            data = response.json()
            account_map = {}
            for account in data:
                if 'accountNumber' in account and 'hashValue' in account:
                    account_map[account['accountNumber']] = account['hashValue']

        self.account_hash_map = account_map
        logger.info(f"Found {len(account_map)} accounts")
        return account_map

    def calc_total(self, account_hash_value):
        try:
            logger.info(f"Fetching positions for account hash: {account_hash_value[:10]}...")
            response = requests.get(
                f"{self.base_url}/accounts/{account_hash_value}?fields=positions", 
                headers=self.headers
            )
            
            if response.status_code != 200:
                logger.error(f"API request failed with status {response.status_code}: {response.text}")
                raise Exception(f"API request failed: {response.status_code}")
            
            response_data = response.json()
            logger.info(f"Response received: {response_data.keys() if isinstance(response_data, dict) else 'Not a dict'}")
            
            data = response_data.get("securitiesAccount", {}).get("positions", [])
            logger.info(f"Found {len(data)} positions")

            options = [
                pos for pos in data
                if pos.get("instrument", {}).get("assetType") == "OPTION"
                and pos.get("shortQuantity", 0) > 0
            ]
            logger.info(f"Found {len(options)} short option positions")

            uvxy = [pos for pos in options if pos["instrument"].get("underlyingSymbol") == "UVXY"]
            other = [pos for pos in options if pos["instrument"].get("underlyingSymbol") != "UVXY"]

            uvxy_total = sum(pos.get("shortQuantity", 0) for pos in uvxy)
            other_total = sum(pos.get("shortQuantity", 0) for pos in other)
            total = (500 * uvxy_total) + (200 * other_total) 
            
            logger.info(f"Calculated totals - UVXY: {uvxy_total}, Other: {other_total}, Total: {total}")
        
            return {
                "total": total,
                "uvxy_total": uvxy_total,
                "other_total": other_total,
                "uvxy_options": uvxy,
                "other_options": other
            }
        except Exception as e:
            logger.error(f"Error in calc_total: {str(e)}")
            raise

def generate_code_verifier():
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("utf-8").rstrip("=")

def generate_code_challenge(verifier):
    digest = hashlib.sha256(verifier.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).decode("utf-8").rstrip("=")

def construct_init_auth_url():
    code_verifier = generate_code_verifier()
    code_challenge = generate_code_challenge(code_verifier)
    
    auth_url = (
        "https://api.schwabapi.com/v1/oauth/authorize"
        f"?client_id={APP_KEY}"
        f"&redirect_uri={REDIRECT_URI}"
        f"&response_type=code"
        f"&scope=readonly"
        f"&code_challenge={code_challenge}"
        f"&code_challenge_method=S256"
    )
    
    return auth_url, code_verifier

def construct_headers_and_payload(returned_url, code_verifier):
    # Extract the authorization code from the returned URL
    if 'code=' in returned_url:
        code_start = returned_url.index('code=') + 5
        code_end = returned_url.find('&', code_start)
        if code_end == -1:
            code_end = len(returned_url)
        response_code = returned_url[code_start:code_end]
        
        # Clean up the authorization code - remove any URL encoding and ensure proper length
        import urllib.parse
        response_code = urllib.parse.unquote(response_code)
        
        # Remove any trailing characters that might cause issues
        response_code = response_code.strip()
        
        # Log the extracted code for debugging
        logger.info(f"Extracted authorization code: {response_code[:20]}... (length: {len(response_code)})")
        
        # Validate the code length
        if len(response_code) % 4 != 0:
            logger.warning(f"Authorization code length {len(response_code)} is not a multiple of 4")
            # Try to pad it if needed
            padding_needed = 4 - (len(response_code) % 4)
            response_code += "=" * padding_needed
            logger.info(f"Padded code to length {len(response_code)}")
    else:
        raise ValueError("No authorization code found in URL")

    # Use the same approach as j.ipynb - get refresh token first
    credentials = f"{APP_KEY}:{APP_SECRET}"
    base64_credentials = base64.b64encode(credentials.encode("utf-8")).decode("utf-8")

    headers = {
        "Authorization": f"Basic {base64_credentials}",
        "Content-Type": "application/x-www-form-urlencoded",
    }

    # First get the initial tokens
    initial_payload = {
        "grant_type": "authorization_code",
        "code": response_code,
        "redirect_uri": REDIRECT_URI,
        "code_verifier": code_verifier
    }

    return headers, initial_payload

def retrieve_tokens(headers, payload):
    response = requests.post(
        url="https://api.schwabapi.com/v1/oauth/token",
        headers=headers,
        data=payload,
    )
    
    if response.status_code != 200:
        raise Exception(f"Token request failed: {response.text}")
    
    return response.json()

def refresh_token_method(client_id, client_secret, refresh_token):
    """Same method as used in j.ipynb"""
    url = "https://api.schwabapi.com/v1/oauth/token"
    
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": "Basic " + base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    }

    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token
    }

    response = requests.post(url, headers=headers, data=data)
    response.raise_for_status()  # raise exception if HTTP error
    token_data = response.json()
    return token_data["access_token"]

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/debug_session')
def debug_session():
    """Debug endpoint to check session contents"""
    session_data = {
        'has_code_verifier': 'code_verifier' in session,
        'has_access_token': 'access_token' in session,
        'has_refresh_token': 'refresh_token' in session,
        'session_keys': list(session.keys()),
        'code_verifier_length': len(session.get('code_verifier', '')) if session.get('code_verifier') else 0,
        'access_token_length': len(session.get('access_token', '')) if session.get('access_token') else 0,
        'refresh_token_length': len(session.get('refresh_token', '')) if session.get('refresh_token') else 0
    }
    return jsonify(session_data)

@app.route('/test_url_parsing', methods=['POST'])
def test_url_parsing():
    """Test endpoint to debug URL parsing"""
    try:
        returned_url = request.form['returned_url']
        
        # Extract the authorization code from the returned URL
        if 'code=' in returned_url:
            code_start = returned_url.index('code=') + 5
            code_end = returned_url.find('&', code_start)
            if code_end == -1:
                code_end = len(returned_url)
            response_code = returned_url[code_start:code_end]
            
            # Clean up the authorization code
            import urllib.parse
            response_code = urllib.parse.unquote(response_code)
            response_code = response_code.strip()
            
            return jsonify({
                "original_url": returned_url,
                "extracted_code": response_code,
                "code_length": len(response_code),
                "is_multiple_of_4": len(response_code) % 4 == 0,
                "code_start": code_start,
                "code_end": code_end
            })
        else:
            return jsonify({"error": "No authorization code found in URL"})
            
    except Exception as e:
        return jsonify({"error": str(e)})

@app.route('/auth')
def auth():
    auth_url, code_verifier = construct_init_auth_url()
    # Store code_verifier in session for later use
    session['code_verifier'] = code_verifier
    logger.info(f"Stored code_verifier in session: {code_verifier[:10]}...")
    logger.info(f"Session contents: {dict(session)}")
    return render_template('auth.html', auth_url=auth_url)

@app.route('/process_auth', methods=['POST'])
def process_auth():
    try:
        returned_url = request.form['returned_url']
        code_verifier = session.get('code_verifier')
        
        logger.info(f"Processing auth with returned_url: {returned_url}")
        logger.info(f"Processing auth with code_verifier: {code_verifier[:10] if code_verifier else 'None'}...")
        logger.info(f"Session contents: {dict(session)}")
        
        if not code_verifier:
            return jsonify({"error": "No code verifier found. Please restart the auth process."}), 400
        
        # Get initial tokens using authorization code
        headers, payload = construct_headers_and_payload(returned_url, code_verifier)
        initial_tokens = retrieve_tokens(headers, payload)
        
        logger.info("Got initial tokens, now getting access token using refresh token approach")
        
        # Now use the same approach as j.ipynb - use refresh token to get access token
        refresh_token = initial_tokens.get('refresh_token')
        if not refresh_token:
            return jsonify({"error": "No refresh token received from initial auth"}), 400
        
        # Use the refresh_token method like in j.ipynb
        access_token = refresh_token_method(APP_KEY, APP_SECRET, refresh_token)
        
        # Store tokens in session
        session['access_token'] = access_token
        session['refresh_token'] = refresh_token
        
        logger.info("Successfully stored tokens in session using j.ipynb approach")
        return jsonify({"success": True, "message": "Authentication successful!"})
        
    except Exception as e:
        logger.error(f"Authentication error: {str(e)}")
        return jsonify({"error": str(e)}), 400

@app.route('/calculate_totals')
def calculate_totals():
    access_token = session.get('access_token')
    
    logger.info(f"Calculating totals with access_token: {access_token[:10] if access_token else 'None'}...")
    logger.info(f"Session contents: {dict(session)}")
    
    if not access_token:
        return jsonify({"error": "No access token found. Please authenticate first."}), 401
    
    try:
        logger.info("Creating AccountsTrading instance...")
        accounts = AccountsTrading(access_token)
        logger.info(f"AccountsTrading instance created successfully. Found {len(accounts.account_hash_map)} accounts.")
        
        if not accounts.account_hash_map:
            return jsonify({"error": "No accounts found or failed to retrieve account information"}), 400
        
        results = {}
        
        for account_number, hash_value in accounts.account_hash_map.items():
            logger.info(f"Processing account {account_number} with hash {hash_value[:10]}...")
            try:
                account_total = accounts.calc_total(hash_value)
                results[account_number] = account_total
                logger.info(f"Successfully calculated totals for account {account_number}")
            except Exception as e:
                logger.error(f"Error calculating totals for account {account_number}: {str(e)}")
                results[account_number] = {"error": str(e)}
        
        logger.info(f"Calculation completed. Results: {results}")
        return jsonify(results)
        
    except Exception as e:
        logger.error(f"Calculation error: {str(e)}")
        import traceback
        logger.error(f"Full traceback: {traceback.format_exc()}")
        return jsonify({"error": str(e)}), 400

@app.route('/refresh_token')
def refresh_token():
    refresh_token = session.get('refresh_token')
    
    logger.info(f"Refreshing token with refresh_token: {refresh_token[:10] if refresh_token else 'None'}...")
    logger.info(f"Session contents: {dict(session)}")
    
    if not refresh_token:
        return jsonify({"error": "No refresh token found. Please authenticate first."}), 401
    
    try:
        url = "https://api.schwabapi.com/v1/oauth/token"
        
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": "Basic " + base64.b64encode(f"{APP_KEY}:{APP_SECRET}".encode()).decode()
        }

        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token
        }

        response = requests.post(url, headers=headers, data=data)
        response.raise_for_status()
        
        token_data = response.json()
        session['access_token'] = token_data["access_token"]
        
        logger.info("Successfully refreshed access token in session")
        return jsonify({"success": True, "message": "Token refreshed successfully!"})
        
    except Exception as e:
        logger.error(f"Token refresh error: {str(e)}")
        return jsonify({"error": str(e)}), 400

if __name__ == '__main__':
    app.run(debug=True, port=5000)
