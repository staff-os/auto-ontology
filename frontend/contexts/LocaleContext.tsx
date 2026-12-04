// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { createContext, useCallback, useContext, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { DEFAULT_LOCALE, LOCALE_COOKIE, resolveLocale, translate } from '@/lib/i18n';
import type { Locale, TranslationValues } from '@/types/i18n';

const LocaleContext = createContext<{ locale: Locale; setLocale: (locale: Locale) => void }>({
	locale: DEFAULT_LOCALE,
	setLocale: () => {},
});

/** 首屏使用服务端 Cookie；切换时保留当前页面、表单和查询状态。 */
export const LocaleProvider = ({
	initialLocale,
	children,
}: {
	initialLocale: Locale;
	children: React.ReactNode;
}) => {
	const [locale, setCurrentLocale] = useState(initialLocale);
	const router = useRouter();
	const setLocale = useCallback(
		(value: Locale) => {
			const next = resolveLocale(value);
			document.cookie = `${LOCALE_COOKIE}=${next}; Path=/; Max-Age=31536000; SameSite=Lax${window.location.protocol === 'https:' ? '; Secure' : ''}`;
			document.documentElement.lang = next;
			setCurrentLocale(next);
			// 刷新服务端组件，不重新加载浏览器或清空客户端业务状态。
			router.refresh();
		},
		[router],
	);
	const value = useMemo(() => ({ locale, setLocale }), [locale, setLocale]);
	return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
};

export const useTranslation = () => {
	const { locale, setLocale } = useContext(LocaleContext);
	const t = useCallback(
		(message: string, values?: TranslationValues) => translate(locale, message, values),
		[locale],
	);
	return { locale, setLocale, t };
};
