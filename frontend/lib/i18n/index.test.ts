// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { resolveLocale, translate } from './index';
import zhCN from './zh-CN.json';

describe('界面语言偏好与词典', () => {
	it('首次访问和无效偏好使用中文，已选英文保持英文', () => {
		for (const value of [undefined, null, '', 'fr', 'en-US', '<script>']) {
			expect(resolveLocale(value)).toBe('zh-CN');
		}
		expect(resolveLocale('zh-CN')).toBe('zh-CN');
		expect(resolveLocale('en')).toBe('en');
	});

	it('中英文共用消息标识，缺失文案保留原文', () => {
		expect(translate('zh-CN', 'New Chat')).toBe('新建对话');
		expect(translate('en', 'New Chat')).toBe('New Chat');
		expect(translate('zh-CN', 'constructor')).toBe('constructor');
		expect(translate('zh-CN', 'toString')).toBe('toString');
		expect(translate('zh-CN', 'External service diagnostic')).toBe(
			'External service diagnostic',
		);
	});

	it('插入业务名称时不翻译或二次解析它', () => {
		const name = 'Name {value1} <销售表>';
		expect(translate('zh-CN', 'Remove {value0}', { value0: name })).toBe(`移除 ${name}`);
		expect(translate('en', 'Remove {value0}', { value0: name })).toBe(`Remove ${name}`);
		expect(
			translate('zh-CN', '{first}-{last} out of {total}', { first: 0, last: 0, total: 0 }),
		).toBe('第 0–0 条，共 0 条');
	});

	it('每个中文词条都有内容，并完整保留原文的插值参数', () => {
		const placeholders = (text: string) =>
			[...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
		for (const [key, value] of Object.entries(zhCN)) {
			expect(value.trim(), key).not.toBe('');
			expect(placeholders(value), key).toEqual(placeholders(key));
		}
	});
});
