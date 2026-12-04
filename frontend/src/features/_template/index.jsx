import React, { useState } from 'react';
import axios from 'axios';

// 元件會收到：
//   apiUrl   後端網址
//   policies 目前使用者在「我的保單」頁加入的保單（已驗證格式）
//   customer 客戶資料（可能是空物件）
function Example({ apiUrl, policies }) {
  const [msg, setMsg] = useState('');

  const ping = async () => {
    // 呼叫 backend/features/<你的功能>.py 提供的端點
    const { data } = await axios.post(`${apiUrl}/api/features/example/ping`, { policies });
    setMsg(data.message);
  };

  return (
    <div>
      <h2 className="text-2xl font-bold mb-4">功能範本</h2>
      <p className="text-gray-600 mb-4">目前有 {policies.length} 張保單</p>
      <button onClick={ping} className="bg-purple-600 text-white px-4 py-2 rounded-lg">呼叫後端</button>
      {msg && <p className="mt-3 text-green-700">{msg}</p>}
    </div>
  );
}

// id 不可與其他功能重複；title 會顯示在分頁上
export default { id: 'example', title: '功能範本', component: Example };
