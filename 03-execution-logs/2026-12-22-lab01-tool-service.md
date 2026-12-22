# 2026-12-22 Lab01 最小工具服务

## 本次目标
搭出 Lab01 工具服务并验证正常/越界/缺字段三种情况。

## 执行步骤
建目录和文件：

![image-20261222163029553](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222163029553.png)

安装依赖：

![image-20261222163139050](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222163139050.png)

启动服务：观察到了 Uvicorn running on ...

![image-20261222163246304](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222163246304.png)

1. 测试 write_file：正常写入

![image-20261222163614101](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222163614101.png)

结果：

![image-20261222163726407](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222163726407.png)

测试正常读取 read_file：

![image-20261222163841935](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222163841935.png)

结果：

![image-20261222163907117](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222163907117.png)

1. 测试越界：

![image-20261222164016561](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222164016561.png)

结果：

![image-20261222164052736](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222164052736.png)

1. 测试缺字段：

![image-20261222164218364](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222164218364.png)

结果：

![image-20261222164242148](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261222164242148.png)

## 问题
- 遇到的问题和解决方式：

## 结论
今天真正理解了：Schema 只管形状，路径边界要单独做。

## 关联
- Lab：[README](../../02-labs/lab01-tool-service/README.md)
- 设计笔记：[NOTES](../../02-labs/lab01-tool-service/NOTES.md)