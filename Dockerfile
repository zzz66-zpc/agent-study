# 用官方 slim 镜像：体积小、自带 Python 3.12
FROM python:3.12-slim

# 容器内的工作目录（后面所有命令都在这里执行）
WORKDIR /app

# ① 先只拷依赖清单，装依赖
#    这样改了业务代码不会让 pip 重装（Docker 分层缓存）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ② 再拷业务代码
COPY bmi.py db.py app.py ./

# 声明容器对外提供 8000 端口（只是说明，真正映射靠 -p）
EXPOSE 8000

# 健康检查：Docker 每隔 30 秒访问 /health，失败 3 次就认为不健康
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status==200 else 1)"

# 启动命令：必须用 0.0.0.0，监听 127.0.0.1 容器外访问不到
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
