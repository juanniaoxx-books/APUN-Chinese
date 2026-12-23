# UNIX 环境高级编程

**Advanced Programming in the UNIX Environment**

中文译注 · W. Richard Stevens、Stephen A. Rago · Addison-Wesley, 2013 · 第三版

[书库首页](https://juanniaoxx.github.io/CS-Books-Chinese/) · [开始阅读](https://juanniaoxx-books.github.io/APUN-Chinese/) · [完整目录](https://juanniaoxx-books.github.io/APUN-Chinese/contents/) · [术语表](https://juanniaoxx-books.github.io/APUN-Chinese/glossary/) · [GitHub 源码](https://github.com/juanniaoxx-books/APUN-Chinese)

> 从文件 I/O 到线程与 IPC，逐章讲透 UNIX 系统调用与可移植编程。

## 导读

《UNIX 环境高级编程》是 UNIX/Linux 系统编程的经典之作。全书以 POSIX 接口为主线，从文件 I/O、文件和目录、标准 I/O 库，一路讲到进程环境与控制、信号、线程、高级 I/O、进程间通信和网络 IPC。

每个接口都给出函数原型、返回值、errno 语义与可运行示例，并反复提醒不同 UNIX 实现之间的可移植性差异。它既可以作为从头建立知识框架的教材，也可以作为排查系统调用问题的案头参考。

**适合读者**：有 C 语言基础、希望理解 libc 与内核边界的人；需要编写守护进程、服务端程序或排查系统调用的工程师。

**阅读建议**

- 第 1–6 章打底：文件 I/O、文件和目录、标准 I/O 与系统数据文件。
- 第 7–13 章进入进程、信号、线程与守护进程。
- 第 14–17 章高级 I/O 与 IPC，第 18–21 章终端、伪终端与两个完整案例。

## 内容概览

正文第 1–21 章；附录 A–C 与索引未收录。

| 卷 | 主题 | 范围 | 篇数 |
| --- | --- | --- | --- |
| 第一卷 | 正文 | 第 1–21 章 | 21 |

<details>
<summary>展开完整章目（21 篇）</summary>

- 第 1 章　UNIX 系统概述
- 第 2 章　UNIX 标准化与实现
- 第 3 章　文件 I/O
- 第 4 章　文件和目录
- 第 5 章　标准 I/O 库
- 第 6 章　系统数据文件和信息
- 第 7 章　进程环境
- 第 8 章　进程控制
- 第 9 章　进程关系
- 第 10 章　信号
- 第 11 章　线程
- 第 12 章　线程控制
- 第 13 章　守护进程
- 第 14 章　高级 I/O
- 第 15 章　进程间通信
- 第 16 章　网络 IPC：套接字
- 第 17 章　高级 IPC
- 第 18 章　终端 I/O
- 第 19 章　伪终端
- 第 20 章　数据库函数库
- 第 21 章　与网络打印机通信

</details>

## 译本特色

- 21 章正文全译，示例、errno 与返回值细节完整保留。
- 218 幅插图按章归档，编号沿用原书。
- 术语首次出现写作「中文（English）」，书末[术语表](https://juanniaoxx-books.github.io/APUN-Chinese/glossary/)收录 820 条。
- 全文可检索，支持浅色/深色模式、字号调节与阅读进度；插图可点击放大；代码块可一键复制。

## 书库导航

同一书架上的全部书目：

| 分类 | 书目 |
| --- | --- |
| 系统与底层 | [操作系统：三个简单部分](https://juanniaoxx-books.github.io/OSTEP_Chinese/) · **UNIX 环境高级编程** · [Linux/UNIX 系统编程接口](https://juanniaoxx-books.github.io/Linux-UNIX-/) · [深入理解计算机系统](https://juanniaoxx-books.github.io/CSAPP-Chinese/) · [计算机程序的构造和解释](https://juanniaoxx-books.github.io/SICP-Chinese/) |
| C++ 语言与工程 | [C++ Primer 第 5 版](https://juanniaoxx-books.github.io/C-Primer_Chinese/) · [Effective C++ 双卷中文译注](https://juanniaoxx-books.github.io/Effective-morden-C-Chinese-Version/) · [C++ 模板：完整指南](https://juanniaoxx-books.github.io/Cpp_Templates-Chinese-Version/) · [C++ 并发编程实战](https://juanniaoxx-books.github.io/C-Concurrency-in-Action-Chinese-Version/) · [STL源码剖析](https://juanniaoxx-books.github.io/STL-/) |
| 数据、网络与算法 | [数据库系统概念](https://juanniaoxx-books.github.io/CMU15445_Book/) · [数据密集型应用系统设计](https://juanniaoxx-books.github.io/DDIA-Chinese/) · [算法导论](https://juanniaoxx-books.github.io/CLRS-Chinese/) · [深入浅出 SQL](https://juanniaoxx-books.github.io/Head-First-SQL-Chinese/) · [计算机网络：自顶向下方法](https://juanniaoxx-books.github.io/ComputerNetwork_Top_to_Down_Chinese/) · [破解编程面试：189 道编程题与解答](https://juanniaoxx-books.github.io/CTCI-Chinese-Version/) |
| 数学基础 | [具体数学](https://juanniaoxx-books.github.io/Concrete-Mathematics-Chinese/) |

## 版权说明

本书译文仅供学习交流。原书版权归 W. Richard Stevens、Stephen A. Rago 与 Addison-Wesley, 2013 所有，请勿用于商业用途。
