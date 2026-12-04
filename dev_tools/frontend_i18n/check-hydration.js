// 中英文界面现场验收；由 Playwright CLI 的 run-code --filename 执行。
async (page) => {
 const errors=[];
 const onError=error=>errors.push(error.message);
 page.on('pageerror',onError);
 const results=[];
 try {
  for(const locale of ['zh-CN','en','zh-CN','en','zh-CN']){
   await page.locator('select').first().selectOption(locale);
   await page.reload();
   await page.getByRole('button',{name:locale==='en'?'Create New Connection':'新建连接',exact:true}).waitFor();
   await page.waitForLoadState('networkidle');
   results.push({locale,htmlLang:await page.evaluate(()=>document.documentElement.lang),pageErrors:errors.length});
  }
  if(errors.length) throw new Error(JSON.stringify(errors));
  return {repeatReloads:results,passed:true};
 }finally{page.off('pageerror',onError);}
}
