// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useTranslation } from '@/contexts/LocaleContext';
import { resolveLocale } from '@/lib/i18n';

export const LanguageSwitcher = () => {
	const { locale, setLocale, t } = useTranslation();
	return (
		<select
			aria-label={t('Interface language')}
			value={locale}
			onChange={(event) => setLocale(resolveLocale(event.target.value))}
			className="h-8 max-w-28 shrink-0 rounded-md border border-zinc-300 bg-surface-default px-2 text-sm text-body outline-none focus-visible:ring-2 focus-visible:ring-action dark:border-zinc-600"
		>
			<option value="zh-CN" lang="zh-CN">
				简体中文
			</option>
			<option value="en" lang="en">
				English
			</option>
		</select>
	);
};
