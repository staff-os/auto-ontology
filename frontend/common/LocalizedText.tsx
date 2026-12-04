// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useTranslation } from '@/contexts/LocaleContext';
import type { TranslationValues } from '@/types/i18n';

/** 供服务端组件和静态 JSX 文案使用，不增加额外 DOM 元素。 */
export const LocalizedText = ({
	message,
	values,
}: {
	message: string;
	values?: TranslationValues;
}) => {
	const { t } = useTranslation();
	return t(message, values);
};
