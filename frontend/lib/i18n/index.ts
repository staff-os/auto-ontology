// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { Locale, TranslationValues } from '@/types/i18n';
import zhCN from './zh-CN.json';

export const LOCALE_COOKIE = 'auto-ontology-locale';
export const DEFAULT_LOCALE: Locale = 'zh-CN';

/** 忽略无效偏好，首次访问统一使用中文，不受浏览器语言影响。 */
export const resolveLocale = (value?: string | null): Locale =>
	value === 'en' ? 'en' : DEFAULT_LOCALE;

/** 只翻译调用方明确标记的界面文案；缺失词条保留英文。 */
export const translate = (locale: Locale, message: string, values?: TranslationValues): string => {
	const dictionary: Record<string, string> = zhCN;
	const translated =
		locale === 'zh-CN' && Object.hasOwn(dictionary, message) ? dictionary[message] : message;
	return values
		? translated.replace(/\{(\w+)\}/g, (token, key: string) =>
				Object.hasOwn(values, key) ? String(values[key]) : token,
			)
		: translated;
};
