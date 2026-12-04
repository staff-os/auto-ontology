// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { cookies } from 'next/headers';
import { LOCALE_COOKIE, resolveLocale, translate } from './index';

/** 服务端标题和客户端共享同一语言偏好，避免刷新后标题恢复英文。 */
export const localizedMetadata = async (title: string) => {
	const locale = resolveLocale((await cookies()).get(LOCALE_COOKIE)?.value);
	return { title: translate(locale, title) };
};
