const {createRequire}=require('node:module');
const path=require('node:path');
const fs=require('node:fs');
const requireDashboard=createRequire(path.resolve('dashboard/package.json'));
const {chromium}=requireDashboard('@playwright/test');
(async()=>{
 const browser=await chromium.launch({headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 const response=await fetch('http://localhost:8000/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'admin@gss.test',password:'GssDemo123!'})});
 const auth=await response.json();
 await page.goto('http://localhost:5173/login');
 await page.getByLabel('Email',{exact:true}).fill('admin@gss.test');
 await page.getByLabel('Password',{exact:true}).fill('GssDemo123!');
 await page.getByRole('button',{name:'Sign in',exact:true}).click();
 await page.waitForURL('**/boards');
 for(const route of ['boards','approvals','needs-review','manager','settings']){
   await page.goto('http://localhost:5173/'+route);
   await page.waitForTimeout(3500);
   const body=await page.locator('body').innerText();
   const heads=await page.locator('h1,h2').allTextContents();
   const failure=/Connection lost|Could not load|Unable to load|Something went wrong/i.test(body);
   console.log(JSON.stringify({route,headings:heads,body_excerpt:body.slice(0,1200),failure}));
   await page.screenshot({path:'docs/audit/2026-12-14/screen-'+route+'.png',fullPage:true});
 }
 const tokenResponse=await fetch('http://localhost:8000/branch-screen/token',{method:'POST',headers:{Authorization:'Bearer '+auth.token,'Content-Type':'application/json'},body:JSON.stringify({hours:1})});
 const display=await tokenResponse.json();
 const publicPage=await browser.newPage();
 await publicPage.goto('http://localhost:5173/branch-screen?token='+encodeURIComponent(display.token));
 await publicPage.waitForTimeout(3500);
 console.log(JSON.stringify({route:'branch-screen (no dashboard login)',headings:await publicPage.locator('h1,h2').allTextContents(),body_excerpt:(await publicPage.locator('body').innerText()).slice(0,800)}));
 await publicPage.screenshot({path:'docs/audit/2026-12-14/screen-branch.png',fullPage:true});
 console.log('BROWSER_PAGE_ERRORS '+JSON.stringify(errors));
 await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
