// 中英文界面现场验收；由 Playwright CLI 的 run-code --filename 执行。
async (page) => {
 const base='http://10.0.14.55:18040';
 const errors=[];
 const failedResponses=[];
 const onError=error=>errors.push(error.message);
 const onResponse=response=>{if(response.status()>=500) failedResponses.push({url:response.url(),status:response.status()});};
 page.on('pageerror',onError); page.on('response',onResponse);
 const results=[];
 try {
  const paths=['/settings/connections','/settings/users','/settings/zones','/settings/rules','/settings/semantic-input','/settings/tags','/settings/import-export','/settings/management','/settings/sso','/exploration','/discovery','/analysis','/analytics','/data'];
  for(const path of paths){
   const response=await page.goto(base+path);
   await page.getByRole('combobox',{name:'界面语言',exact:true}).waitFor();
   await page.waitForLoadState('networkidle');
   if(response.status()!==200) throw new Error(path+' HTTP '+response.status());
   results.push({path,status:response.status(),htmlLang:await page.locator('html').getAttribute('lang'),text:(await page.locator('body').innerText()).slice(0,1000)});
  }
  await page.screenshot({path:'docs/evidence/i18n/data-zh.png',fullPage:true});
  await page.goto(base+'/settings/connections');
  await page.getByRole('button',{name:'新建连接',exact:true}).click();
  await page.getByRole('button',{name:'选择连接器',exact:true}).waitFor();
  await page.screenshot({path:'docs/evidence/i18n/connection-dialog-zh.png',fullPage:true});
  await page.getByRole('button',{name:'取消',exact:true}).click();
  await page.getByRole('combobox',{name:'界面语言',exact:true}).selectOption('en');
  await page.getByRole('button',{name:'Create New Connection',exact:true}).click();
  await page.getByRole('button',{name:'Select Connector',exact:true}).waitFor();
  await page.screenshot({path:'docs/evidence/i18n/connection-dialog-en.png',fullPage:true});
  await page.getByRole('button',{name:'Cancel',exact:true}).click();
  await page.getByRole('combobox',{name:'Interface language',exact:true}).selectOption('zh-CN');
  await page.waitForLoadState('networkidle');
  if(errors.length || failedResponses.length) throw new Error(JSON.stringify({errors,failedResponses}));
  return {passed:true,pages:results,dialogChineseAndEnglish:true,pageErrors:errors,serverErrors:failedResponses};
 } finally {page.off('pageerror',onError); page.off('response',onResponse);}
}
