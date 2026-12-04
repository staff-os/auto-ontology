// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/** 支持的界面语言；不改变数据库内容或模型回答的语言。 */
export type Locale = 'zh-CN' | 'en';

export type TranslationValues = Record<string, string | number>;
