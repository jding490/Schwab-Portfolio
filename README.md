# Schwab Account Calculator Webapp

A Flask-based web application that integrates with the Schwab API to authenticate users and calculate account totals for option positions.

## Features

- **OAuth Authentication**: Secure authentication with Schwab API using PKCE flow
- **Account Analysis**: Calculate totals for UVXY and other option positions
- **Modern UI**: Beautiful, responsive interface with Bootstrap and custom styling
- **Separate Auth Window**: Authentication opens in a separate window for better UX
- **Token Management**: Automatic token refresh and session management

## Prerequisites

- Python 3.8 or higher
- Schwab API credentials (app_key, app_secret, redirect_uri)
- A `.env` file with your credentials

## Installation

1. **Clone or download the project files**

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Set up environment variables**:
   Create a `.env` file in the root directory with:
   ```
   app_key=your_schwab_app_key
   app_secret=your_schwab_app_secret
   redirect_uri=your_redirect_uri
   ```

## Usage

1. **Start the application**:
   ```bash
   python app.py
   ```

2. **Open your browser** and navigate to `http://localhost:5000`

3. **Authentication Process**:
   - Click "Open Auth Window" to start the authentication process
   - A new window will open with Schwab's authentication page
   - Complete the authentication on Schwab's site
   - Copy the returned URL from your browser's address bar
   - Paste the URL into the main application and click "Process"

4. **Calculate Account Totals**:
   - After successful authentication, click "Calculate Account Totals"
   - View results for each account showing:
     - Total calculated value
     - UVXY options count and value
     - Other options count and value

## File Structure

```
schwab/
├── app.py              # Main Flask application
├── templates/          # HTML templates
│   ├── index.html     # Main application page
│   └── auth.html      # Authentication window
├── requirements.txt    # Python dependencies
├── .env               # Environment variables (create this)
├── i.py              # Original auth script
└── j.ipynb           # Original calculation notebook
```

## API Integration

The webapp integrates the functionality from:
- **`i.py`**: OAuth authentication flow with PKCE
- **`j.ipynb`**: Account position calculation and analysis

## Security Features

- PKCE (Proof Key for Code Exchange) authentication flow
- Secure token storage in Flask sessions
- Environment variable configuration for sensitive data
- Automatic token refresh handling

## Troubleshooting

### Common Issues

1. **Authentication fails**:
   - Ensure your `.env` file has correct credentials
   - Check that the redirect URI matches exactly
   - Verify the authorization code hasn't expired

2. **Calculation errors**:
   - Ensure you're authenticated first
   - Check that your Schwab account has the required permissions
   - Verify the access token is valid

3. **Port conflicts**:
   - The app runs on port 5000 by default
   - Change the port in `app.py` if needed

### Debug Mode

The application runs in debug mode by default. For production, set `debug=False` in `app.py`.

## API Endpoints

- `GET /`: Main application page
- `GET /auth`: Authentication window
- `POST /process_auth`: Process authentication callback
- `GET /calculate_totals`: Calculate account totals
- `GET /refresh_token`: Refresh access token

## Dependencies

- **Flask**: Web framework
- **python-dotenv**: Environment variable management
- **requests**: HTTP client for API calls
- **pandas**: Data manipulation and analysis
- **loguru**: Advanced logging

## License

This project is for educational and personal use. Ensure compliance with Schwab's API terms of service.

## Support

For issues related to:
- **Schwab API**: Contact Schwab developer support
- **Application**: Check the troubleshooting section above
- **Authentication**: Verify your credentials and redirect URI configuration
