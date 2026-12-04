// 中英文界面现场验收；由 Playwright CLI 的 run-code --filename 执行。
async (page) => {
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  await page.getByRole('heading',{name:'Customer',exact:true}).waitFor();
  const names=await page.getByRole('heading',{level:2}).allTextContents();
  await page.screenshot({path:'docs/evidence/i18n/terms-zh.png',fullPage:true});
  await page.getByRole('combobox',{name:'界面语言',exact:true}).selectOption('en');
  await page.getByRole('textbox',{name:'Search terms',exact:true}).waitFor();
  assert(JSON.stringify(names)===JSON.stringify(await page.getByRole('heading',{level:2}).allTextContents()),'术语名称被翻译');
  await page.screenshot({path:'docs/evidence/i18n/terms-en.png',fullPage:true});
  await page.reload();
  await page.getByRole('textbox',{name:'Search terms',exact:true}).waitFor();
  await page.getByRole('combobox',{name:'Interface language',exact:true}).selectOption('zh-CN');
  await page.getByRole('textbox',{name:'搜索术语',exact:true}).waitFor();
  await page.getByRole('link',{name:'数据',exact:true}).click();
  return {termCount:names.length,termNamesPreserved:true,englishRefreshPersists:true,chineseRestored:true};
}
