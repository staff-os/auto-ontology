// 中英文界面现场验收；由 Playwright CLI 的 run-code --filename 执行。
async (page) => {
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  await page.getByRole('button', {name:'登录', exact:true}).waitFor();
  assert(await page.evaluate(() => document.documentElement.lang) === 'zh-CN', '首次访问不是中文');
  await page.screenshot({path:'docs/evidence/i18n/login-zh.png',fullPage:true});
  await page.getByRole('textbox',{name:'邮箱',exact:true}).fill('language-check@example.local');
  await page.getByRole('combobox',{name:'界面语言',exact:true}).selectOption('en');
  await page.getByRole('button',{name:'Sign in',exact:true}).waitFor();
  assert(await page.getByRole('textbox',{name:'Email',exact:true}).inputValue() === 'language-check@example.local','切换语言丢失登录输入');
  assert(await page.evaluate(() => document.documentElement.lang) === 'en','HTML 语言未更新');
  await page.reload();
  await page.getByRole('button',{name:'Sign in',exact:true}).waitFor();
  assert(await page.getByRole('combobox',{name:'Interface language',exact:true}).inputValue() === 'en','刷新未保留英文偏好');
  await page.screenshot({path:'docs/evidence/i18n/login-en.png',fullPage:true});
  await page.getByRole('combobox',{name:'Interface language',exact:true}).selectOption('zh-CN');
  await page.getByRole('button',{name:'登录',exact:true}).waitFor();
  return {defaultChinese:true,englishSwitch:true,loginInputPreserved:true,refreshPersistsEnglish:true,chineseRestored:true};
}
