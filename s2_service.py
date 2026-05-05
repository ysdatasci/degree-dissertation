import time
import requests
import sqlite3
import json
import logging
from pathlib import Path

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class S2APIError(Exception):
    """S2 API 通用错误"""
    pass

class S2RateLimitError(S2APIError):
    """S2 API 频率限制错误"""
    pass

class S2Service:
    def __init__(self, api_key, cache_db="s2_cache.db"):
        self.api_key = api_key
        self.base_url = "https://api.semanticscholar.org/graph/v1"
        self.headers = {"x-api-key": api_key}
        self.cache_db = cache_db
        self._init_db()
        self.last_request_time = 0

    def _init_db(self):
        """初始化 SQLite 缓存数据库"""
        conn = sqlite3.connect(self.cache_db)
        cursor = conn.cursor()
        # 存储 PaperId 映射 (DOI/Title -> S2PaperId)
        cursor.execute('''CREATE TABLE IF NOT EXISTS paper_mapping 
                          (key TEXT PRIMARY KEY, s2_id TEXT)''')
        # 存储论文详情 (S2PaperId -> Data)
        cursor.execute('''CREATE TABLE IF NOT EXISTS paper_details 
                          (s2_id TEXT PRIMARY KEY, data TEXT, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
        conn.commit()
        conn.close()

    def _wait_for_rate_limit(self, retry_count=0):
        """确保请求频率符合限制，并处理重试时的等待"""
        # 基础等待时间：如果是免费 Key，建议 1.2s 以上
        base_wait = 1.2
        if retry_count > 0:
            # 指数退避：重试次数越多，等待越久 (10s, 30s, 60s...)
            wait_time = min(60, 10 * (2 ** (retry_count - 1)))
            logging.warning(f"触发频率限制，等待 {wait_time} 秒后重试...")
            time.sleep(wait_time)
        else:
            elapsed = time.time() - self.last_request_time
            if elapsed < base_wait:
                time.sleep(base_wait - elapsed)
        
        self.last_request_time = time.time()

    def _get_with_retry(self, url, params=None, method="GET", json_data=None):
        """带有重试机制的请求封装"""
        max_retries = 8 # 增加重试次数，以防短期波动
        for i in range(max_retries + 1):
            self._wait_for_rate_limit(retry_count=i)
            try:
                if method == "GET":
                    response = requests.get(url, headers=self.headers, params=params, timeout=30)
                else:
                    response = requests.post(url, headers=self.headers, params=params, json=json_data, timeout=30)
                
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 429:
                    if i < max_retries: 
                        logging.warning(f"触发 429 频率限制 (第 {i+1} 次尝试): {url}")
                        continue
                    raise S2RateLimitError(f"达到最大重试次数，API 仍然限速 (429): {url}")
                elif response.status_code == 404:
                    # 对于 404，我们给予 2 次重试机会，以防是 S2 内部的暂时性同步问题
                    if i < 2:
                        logging.warning(f"收到 404 (可能为暂时性)，正在进行第 {i+1} 次重试: {url}")
                        time.sleep(2)
                        continue
                    return None # 确认为论文或详情不存在
                elif response.status_code >= 500:
                    if i < max_retries: 
                        logging.warning(f"服务器错误 {response.status_code} (第 {i+1} 次尝试): {url}")
                        continue
                    raise S2APIError(f"S2 服务器返回错误 (Status {response.status_code}): {url}")
                else:
                    raise S2APIError(f"请求失败 (Status {response.status_code}): {url}")
            except requests.exceptions.RequestException as e:
                logging.error(f"网络连接异常 ({url}): {e}")
                if i < max_retries: continue
                raise S2APIError(f"网络连接失败，重试无效: {e}")
        return None

    def get_paper_id(self, doi=None, title=None, s2_id_direct=None):
        """通过 DOI, 标题或直接的 S2PaperId 获取规范的 S2PaperId"""
        if s2_id_direct: # 如果直接提供了 s2_id, 直接返回
            return s2_id_direct

        if doi: doi = doi.strip()
        if title: title = title.strip()
        
        cache_key_doi = f"doi:{doi}" if doi else None
        cache_key_title = f"title:{title}" if title else None
        
        conn = sqlite3.connect(self.cache_db)
        try:
            if cache_key_doi:
                res = conn.execute("SELECT s2_id FROM paper_mapping WHERE key = ?", (cache_key_doi,)).fetchone()
                if res: return res[0]
            if cache_key_title:
                res = conn.execute("SELECT s2_id FROM paper_mapping WHERE key = ?", (cache_key_title,)).fetchone()
                if res: return res[0]

            self._wait_for_rate_limit()
            s2_id = None
            
            # 尝试将传入的 ID 作为各种可能的标识符进行查询
            if doi:
                url = f"{self.base_url}/paper/{doi}"
                data = self._get_with_retry(url, params={"fields": "paperId"})
                if data:
                    s2_id = data.get('paperId')
                    if s2_id: conn.execute("INSERT OR REPLACE INTO paper_mapping (key, s2_id) VALUES (?, ?)", (cache_key_doi or f"id:{doi}", s2_id))

            # 如果 ID 查询失败，回退到标题搜索
            if not s2_id and title:
                url = f"{self.base_url}/paper/search"
                params = {"query": title, "limit": 1, "fields": "paperId"}
                data = self._get_with_retry(url, params=params)
                if data:
                    s2_id = data['data'][0]['paperId'] if data.get('data') else None
                    if s2_id: conn.execute("INSERT OR REPLACE INTO paper_mapping (key, s2_id) VALUES (?, ?)", (cache_key_title, s2_id))

            conn.commit()
            return s2_id
        finally:
            if conn:
                conn.close()

    def get_paper_network(self, s2_id):
        """获取论文的引文网络 (Citations 和 References)，直接读取缓存或从 API 获取"""
        if not s2_id: return None

        conn = sqlite3.connect(self.cache_db)
        try:
            res = conn.execute("SELECT data FROM paper_details WHERE s2_id = ?", (s2_id,)).fetchone()
            if res:
                data = json.loads(res[0])
                # --- 核心改进：识别并修复现有缓存中的“坏数据” ---
                cit_count = data.get('citationCount', 0)
                cit_list = data.get('citations') or []
                ref_count = data.get('referenceCount', 0)
                ref_list = data.get('references') or []
                
                # 如果账面有数但列表为空，极有可能是之前因为故障存入的残缺数据
                # 但是，如果该记录带有 is_verified 标记，说明这是 API 确认过的真实状态
                is_suspicious = (cit_count > 0 and not cit_list) or (ref_count > 0 and not ref_list)
                if not is_suspicious or data.get('is_verified'):
                    return data
                logging.info(f"检测到疑似损坏的旧版缓存，将尝试重新抓取以进行验证: {s2_id}")

            fields = "paperId,title,referenceCount,citationCount,year"
            url = f"{self.base_url}/paper/{s2_id}"
            data = self._get_with_retry(url, params={"fields": fields})
            
            if data:
                cit_total = data.get('citationCount', 0)
                ref_total = data.get('referenceCount', 0)
                success = True # 引入成功标志位
                
                # 1. 分页获取所有施引文献
                data['citations'] = []
                if cit_total > 0:
                    offset = 0
                    limit = 1000
                    while offset < 10000:
                        cit_url = f"{self.base_url}/paper/{s2_id}/citations"
                        page_json = self._get_with_retry(cit_url, params={"offset": offset, "limit": limit, "fields": "citingPaper.paperId,citingPaper.year"})
                        if page_json:
                            page_data = page_json.get('data', [])
                            if not page_data: break
                            for item in page_data:
                                paper = item.get('citingPaper')
                                if paper and paper.get('paperId'):
                                    data['citations'].append({'paperId': paper['paperId'], 'year': paper.get('year')})
                            offset += len(page_data)
                            if len(page_data) < limit: break
                        else:
                            success = False # 只要有一页抓取失败（API限额），就标记为失败
                            break
                
                # 2. 分页获取所有参考文献
                data['references'] = []
                if success and ref_total > 0:
                    offset = 0
                    limit = 1000
                    while offset < 10000:
                        ref_url = f"{self.base_url}/paper/{s2_id}/references"
                        page_json = self._get_with_retry(ref_url, params={"offset": offset, "limit": limit})
                        if page_json:
                            page_data = page_json.get('data', [])
                            if not page_data: break
                            for item in page_data:
                                paper = item.get('citedPaper')
                                if paper and paper.get('paperId'):
                                    data['references'].append({'paperId': paper['paperId']})
                            offset += len(page_data)
                            if len(page_data) < limit: break
                        else:
                            success = False # 同理
                            break
                
                # 只有在整篇论文的所有引文详情都成功获取的情况下，才存入缓存
                if success:
                    data['is_verified'] = True # 标记该数据已由 API 成功确认（无论是否全）
                    conn.execute("INSERT OR REPLACE INTO paper_details (s2_id, data, timestamp) VALUES (?, ?, CURRENT_TIMESTAMP)", 
                                 (s2_id, json.dumps(data)))
                    conn.commit()
                return data if success else None
        finally:
            if conn:
                conn.close()
        
        return None

    def get_papers_batch(self, s2_ids):
        """批量获取多篇论文的引文数据，并进行 ID 规范化"""
        if not s2_ids: return []
        
        # --- ID 规范化步骤 ---
        normalized_ids = []
        for sid in set(s2_ids): # 使用 set 去重
            # 注意：get_paper_id 内部有缓存，重复解析开销很小
            norm_id = self.get_paper_id(doi=sid, title=sid) if not sid.isalnum() or len(sid) < 30 else self.get_paper_id(doi=None, title=None, s2_id_direct=sid)
            if norm_id:
                normalized_ids.append(norm_id)
            else:
                logging.warning(f"无法将 ID '{sid}' 规范化为 S2 PaperId")
        # ---------------------

        if not normalized_ids: return []
        
        results = []
        to_fetch = []
        conn = sqlite3.connect(self.cache_db)

        for sid in set(normalized_ids):
            res = conn.execute("SELECT data FROM paper_details WHERE s2_id = ?", (sid,)).fetchone()
            if res:
                results.append(json.loads(res[0]))
            else:
                to_fetch.append(sid)
        
        if to_fetch:
            batch_size = 30
            for i in range(0, len(to_fetch), batch_size):
                batch_ids = to_fetch[i:i+batch_size]
                self._wait_for_rate_limit()
                
                url = f"{self.base_url}/paper/batch"
                params = {"fields": "paperId,citationCount,citations.paperId,citations.year"}
                payload = {"ids": batch_ids}
                
                batch_data = self._get_with_retry(url, method="POST", json_data=payload, params=params)
                if batch_data:
                    for paper_data in batch_data:
                        if paper_data and 'paperId' in paper_data:
                            results.append(paper_data)
                            sid = paper_data['paperId']
                            paper_data['is_verified'] = True # 批量获取只要成功，也标记为已验证
                            # 无论数据是否完整，只要请求成功就更新缓存，避免重复查询
                            conn.execute("INSERT OR REPLACE INTO paper_details (s2_id, data, timestamp) VALUES (?, ?, CURRENT_TIMESTAMP)", 
                                         (sid, json.dumps(paper_data)))
                    conn.commit()
        
        conn.close()
        return results

if __name__ == "__main__":
    # 测试代码：直接运行此文件将检查 API 连通性
    TEST_KEY = "ccjRgcLSaF6QnKszh2TcHaQEFLwfKw89a06ebmXl"
    service = S2Service(api_key=TEST_KEY)
    print("正在测试 Semantic Scholar API 连通性...")
    
    test_title = "Attention Is All You Need"
    pid = service.get_paper_id(title=test_title)
    
    if pid:
        print(f"测试成功！识别到论文 ID: {pid}")
        network = service.get_paper_network(pid)
        if network:
            print(f"引文网络获取成功！该论文有 {len(network.get('citations', []))} 条施引文献。")
    else:
        print("测试失败：无法连接到 API 或 Key 无效。")
