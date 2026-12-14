const{createRequire}=require('node:module');const path=require('node:path');const{chromium}=createRequire(path.resolve('dashboard/package.json'))('@playwright/test');
(async()=>{const browser=await chromium.launch({headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}});
await page.goto('http://localhost:5173/login');await page.getByLabel('Email',{exact:true}).fill('admin@gss.test');await page.getByLabel('Password',{exact:true}).fill('GssDemo123!');await page.getByRole('button',{name:'Sign in',exact:true}).click();await page.waitForURL('**/boards');
await page.getByTestId('task-card').filter({hasText:'GSS-SALES-2026-00002'}).first().locator('.card-open').click();
const dialog=page.getByRole('dialog');await dialog.getByText('AI understanding',{exact:true}).waitFor();const body=await dialog.innerText();
for(const text of ['AI understanding','Extracted fields','Confidence','Wrong category?','GSS-SALES-2026-00002'])if(!body.includes(text))throw Error('Missing '+text);
console.log('EMAIL_DRAWER_PASS '+JSON.stringify({headings:await dialog.locator('h2,h3').allTextContents(),body_excerpt:body.slice(0,1600)}));await page.screenshot({path:'docs/audit/2026-12-14/screen-drawer.png',fullPage:true});await browser.close()})().catch(e=>{console.error(e);process.exit(1)});
