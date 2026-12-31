import {defineConfig} from '@playwright/test';import fs from 'node:fs';import path from 'node:path';
const url=new URL(process.env.LOCATOR_URL??'http://127.0.0.1:8792');
if(url.protocol!=='http:'||url.hostname!=='127.0.0.1'||!url.port)throw new Error('Loopback HTTP fixture required');
const out=path.resolve(process.env.LOCATOR_OUT??'runs/manual');
export default defineConfig({
 testDir:'./tests',fullyParallel:true,workers:2,retries:0,forbidOnly:true,timeout:20000,
 reporter:[['list'],['json',{outputFile:path.join(out,'playwright.json')}],['junit',{outputFile:path.join(out,'junit.xml')}],['html',{outputFolder:path.join(out,'html'),open:'never'}]],
 use:{baseURL:url.origin,browserName:'chromium',channel:process.env.PW_CHANNEL||(process.platform==='darwin'&&fs.existsSync('/Applications/Google Chrome.app')?'chrome':undefined),
 headless:true,viewport:{width:1280,height:900},trace:'retain-on-failure',screenshot:'only-on-failure',actionTimeout:5000},outputDir:path.join(out,'artifacts')
});
