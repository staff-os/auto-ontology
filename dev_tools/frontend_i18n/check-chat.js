// 中英文界面现场验收；由 Playwright CLI 的 run-code --filename 执行。
async (page) => {
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  const draft = 'UI i18n 验证：Name / SQL / revenue';
  await page.getByRole('textbox',{name:'请输入问题…',exact:true}).fill(draft);
  const originalUrl = page.url();
  const savedTitles = await page.getByRole('complementary').getByRole('listitem').allTextContents();
  await page.getByRole('combobox',{name:'界面语言',exact:true}).selectOption('en');
  await page.getByRole('textbox',{name:'Ask a Question…',exact:true}).waitFor();
  assert(await page.getByRole('textbox',{name:'Ask a Question…',exact:true}).inputValue()===draft,'切换丢失或修改了对话草稿');
  assert(page.url()===originalUrl,'切换改变了路由');
  assert(JSON.stringify(await page.getByRole('complementary').getByRole('listitem').allTextContents())===JSON.stringify(savedTitles),'历史对话名称被翻译');
  await page.waitForFunction(() => document.title === 'Auto Ontology - Chat');
  await page.screenshot({path:'docs/evidence/i18n/chat-en.png',fullPage:true});
  await page.getByRole('combobox',{name:'Interface language',exact:true}).selectOption('zh-CN');
  await page.getByRole('textbox',{name:'请输入问题…',exact:true}).waitFor();
  assert(await page.getByRole('textbox',{name:'请输入问题…',exact:true}).inputValue()===draft,'切回中文丢失草稿');
  await page.waitForFunction(() => document.title === 'Auto Ontology - 对话');
  await page.screenshot({path:'docs/evidence/i18n/chat-zh.png',fullPage:true});
  await page.getByRole('textbox',{name:'请输入问题…',exact:true}).fill('');
  await page.getByRole('link',{name:'术语表',exact:true}).click();
  return {chatDraftPreserved:true,urlPreserved:true,savedConversationTitlesPreserved:true,documentTitleLocalized:true};
}
