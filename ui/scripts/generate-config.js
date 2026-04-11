#!/usr/bin/env node

import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

function generateConfig() {
  const templatePath = path.join(__dirname, '../public/appConfig.js.template');
  const outputPath = path.join(__dirname, '../public/appConfig.js');
  
  // Read the template
  if (!fs.existsSync(templatePath)) {
    console.error('Template file not found:', templatePath);
    process.exit(1);
  }
  
  let template = fs.readFileSync(templatePath, 'utf8');
  
  // Check if required environment variables are set
  if (!process.env.API_HOST || !process.env.CLIENT_HOST) {
    console.error('Required environment variables API_HOST and CLIENT_HOST must be set');
    process.exit(1);
  }
  
  // Replace placeholders
  const config = template
    .replace(/\$API_HOSTNAME/g, process.env.API_HOST)
    .replace(/\$CLIENT_HOSTNAME/g, process.env.CLIENT_HOST);
  
  // Write the generated config
  fs.writeFileSync(outputPath, config);
  
  console.log(`Generated appConfig.js:\n${config}`);
}

// Run the script
generateConfig();
