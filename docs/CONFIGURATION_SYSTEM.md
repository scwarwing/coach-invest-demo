# 🔧 Systematic Configuration Management

## 🎯 Overview

This project uses a systematic approach to manage API URLs, keys, and other sensitive configuration through environment variables, eliminating the need for hardcoded values throughout the codebase.

## 🏗️ Architecture

### Centralized Configuration
```
.env (root)                     # Single source of truth
├── AWS_API_GATEWAY_URL         # Your actual API Gateway URL
├── AWS_API_GATEWAY_KEY         # Your actual API key
├── AWS_REGION                  # AWS region
└── AWS_S3_BUCKET              # S3 bucket for frontend

↓ Automatically applied to ↓

├── frontend/.env.development   # React development config
├── frontend/.env.production    # React production config
├── frontend/src/services/api.ts # API client
├── frontend/deploy/*.js        # Deployment scripts
├── scripts/dev.py              # Development scripts
└── All other configuration files
```

## 🚀 Usage

### Initial Setup
```bash
# 1. Copy template
cp .env.example .env

# 2. Edit with your actual values
nano .env

# 3. Apply to all files
uv run scripts/dev.py configure
```

### Daily Development
```bash
# Check configuration
uv run scripts/dev.py config

# Start development
uv run scripts/dev.py frontend

# Deploy
uv run scripts/dev.py deploy
```

## 📁 Files Managed

### Automatically Updated Files
When you run `uv run scripts/dev.py configure`, these files are updated:

1. **Frontend API Client**
   - `frontend/src/services/api.ts`

2. **Environment Files**
   - `frontend/.env.development`
   - `frontend/.env.production`

3. **Deployment Scripts**
   - `frontend/deploy/aws-deploy.js`
   - `frontend/deploy/simple-deploy.js`
   - `frontend/deploy/deploy.sh`

4. **Development Scripts**
   - `frontend/start-local.sh`
   - `frontend/start-local.bat`

### Configuration Scripts
- `scripts/load_env.py` - Environment variable loader
- `scripts/apply_config.py` - Configuration applicator
- `scripts/dev.py` - Enhanced with config management

## 🔒 Security Benefits

### Before (Insecure)
- ❌ Hardcoded API URLs in multiple files
- ❌ API keys scattered throughout codebase
- ❌ Risk of committing sensitive values
- ❌ Manual updates required for each file

### After (Secure)
- ✅ Single `.env` file for all configuration
- ✅ Automatic application to all files
- ✅ `.env` files protected by `.gitignore`
- ✅ Placeholder values in committed code
- ✅ Easy configuration validation

## 🛠️ Implementation Details

### Environment Variable Loading
```python
# scripts/load_env.py
def load_env_file(env_file: Path = Path(".env")) -> Dict[str, str]:
    """Load and parse .env file with variable substitution."""
    # Supports ${VAR} substitution
    # Handles quotes and comments
    # Validates required variables
```

### Configuration Application
```python
# scripts/apply_config.py  
def apply_config_to_file(file_path: Path, config: Dict[str, str], patterns: Dict[str, str]) -> bool:
    """Apply configuration using regex pattern replacement."""
    # Creates backups before modification
    # Uses regex patterns for precise replacement
    # Validates changes before writing
```

### Development Integration
```python
# scripts/dev.py
CONFIG = get_config()  # Load from .env
API_GATEWAY_URL = CONFIG.get('AWS_API_GATEWAY_URL', 'placeholder')
```

## 📋 Configuration Variables

### Required Variables
```bash
# .env
AWS_API_GATEWAY_URL=https://your-id.execute-api.region.amazonaws.com/dev
AWS_API_GATEWAY_KEY=your-api-key-here
AWS_REGION=us-east-1
```

### Optional Variables
```bash
AWS_S3_BUCKET=your-frontend-bucket
CUSTOM_DOMAIN=your-domain.com
SSL_CERTIFICATE_ARN=arn:aws:acm:...
DEBUG=false
LOG_LEVEL=info
```

### Auto-Generated Variables
```bash
# These are automatically set based on AWS_* variables
REACT_APP_API_URL=${AWS_API_GATEWAY_URL}
REACT_APP_API_KEY=${AWS_API_GATEWAY_KEY}
REACT_APP_ENVIRONMENT=development
```

## 🔍 Validation & Debugging

### Configuration Validation
```bash
# Check configuration is valid
uv run scripts/load_env.py validate

# Show current configuration (masked sensitive values)
uv run scripts/dev.py config
```

### Troubleshooting
```bash
# Re-apply configuration if files get out of sync
uv run scripts/dev.py configure

# Check if environment variables are loaded
python -c "from scripts.load_env import get_config; print(get_config())"

```

## 🎯 Benefits

### For Developers
- **Single Source of Truth**: All configuration in one place
- **Automatic Updates**: No manual file editing required
- **Validation**: Built-in configuration validation
- **Security**: No risk of committing sensitive values

### For Deployment
- **Environment-Specific**: Different configs for dev/prod
- **Automated**: Configuration applied automatically
- **Consistent**: Same values across all files
- **Traceable**: Clear audit trail of configuration changes

### For Security
- **Protected**: `.env` files never committed
- **Centralized**: All sensitive values in one secure location
- **Validated**: Configuration checked before use
- **Masked**: Sensitive values hidden in logs

## 🚀 Future Enhancements

### Planned Features
- **Multiple Environments**: Support for staging, production configs
- **Secret Management**: Integration with AWS Secrets Manager
- **Configuration Templates**: Environment-specific templates
- **Automated Deployment**: CI/CD integration with configuration

### Extension Points
- **Custom Variables**: Add new configuration variables easily
- **File Patterns**: Extend to new file types
- **Validation Rules**: Add custom validation logic
- **Integration**: Connect with external configuration systems

---

**This systematic approach ensures your sensitive configuration is secure, centralized, and automatically applied throughout the project!** 🔒