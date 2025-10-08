#!/bin/bash

# Script to update exchange API credentials
set -e

info() { echo -e "\033[0;34m$1\033[0m"; }
success() { echo -e "\033[0;32m$1\033[0m"; }
warn() { echo -e "\033[1;33m$1\033[0m"; }
error() { echo -e "\033[0;31m$1\033[0m"; }

echo "🔐 Update Exchange API Credentials"
echo "=================================="
echo ""

warn "⚠️  Trading functionality has been removed from this project"
info "ℹ️  This script is no longer needed since FreqTrade integration has been removed"
info "ℹ️  The application now focuses on market analysis only"

# Create a simple message file instead
echo "Trading functionality removed. Focus on market analysis only." > "trading_disabled.txt"
success "✅ Trading functionality has been disabled"

# Update config using jq
if command -v jq >/dev/null 2>&1; then
    jq --arg api_key "$API_KEY" \
       --arg api_secret "$API_SECRET" \
       --argjson sandbox "$SANDBOX" \
       '.exchange.key = $api_key | 
        .exchange.secret = $api_secret | 
        .exchange.ccxt_config.sandbox = $sandbox |
        .exchange.ccxt_async_config.sandbox = $sandbox' \
       "$CONFIG_FILE" > temp_config.json && mv temp_config.json "$CONFIG_FILE"
    
    success "✅ Successfully updated exchange credentials"
    
    if [ "$SANDBOX" = "true" ]; then
        warn "⚠️  Remember to disable sandbox mode for live trading"
    else
        warn "⚠️  You are now configured for LIVE TRADING"
        warn "⚠️  Make sure to change 'dry_run' to false when ready"
    fi
    
    echo ""
    info "🔄 Restart services to apply changes:"
    
else
    error "❌ jq is required but not installed"
    error "Please install jq or manually update the config file"
    exit 1
fi