import { Button, Input, message, Select } from 'antd'
import { useState } from 'react';

import XLSX from 'xlsx'
import { useOutletContext } from 'react-router-dom';
import useBookStock from './hooks/useBookStock';
import ShelfViews from './shelf/ShelfViews';
import ShelfResults from './shelf/ShelfResults';
import ShelfStats from './shelf/ShelfStats';
import ShelfHeader from './shelf/ShelfHeader';

const { Search } = Input;

const CollectList = ()=>{
    const [grid, setGrid] = useState(true);
    const [query, setQuery] = useState('');
    const [messageApi, contextHolder] = message.useMessage();

    const [selectdata, setSelectData] = useState('name')
    
    const { collections, personal, renderActions } = useOutletContext();
    const books = useBookStock(collections.items);
    const collectdata = (books || []).filter(book =>
        String(book[selectdata] ?? '').toLowerCase().includes(query.trim().toLowerCase()));

    const handleexport = ()=>{
        const cleandata = collectdata.map(item=>({
            id:item.id,
            "图书名称":item.name,
            "图书作者":item.author,
            "出版社":item.publish,
            "图书类别":item.type,
            "出版日期":item.pubdate,
            "ISBN":item.isbn,
            "价格":item.price+'元',
            "内容简介":item.intro
        }))
        const worksheet = XLSX.utils.json_to_sheet(cleandata);
        const workbook = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(workbook, worksheet);

        XLSX.writeFile(workbook, "book.xlsx", { compression: true });

        messageApi.open({
            type: 'success',
            content: '导出成功！',
        });
    }

    return (
        <>
            {contextHolder}
            <ShelfHeader />
            <div className="library-width shelf">
            <ShelfStats books={books} />
            <div className="shelf-toolbar">
            <Select defaultValue="图书名称" style={{ width: 120, }} options={selectoptions} className='bookselector'
                value={selectdata} onChange={setSelectData} />
            <Search placeholder="请输入..." value={query} onSearch={setQuery} onChange={event => setQuery(event.target.value)} enterButton style={{ width: 200, }} />
            <Button type="primary" className="exportBook" ghost onClick={handleexport}>导出图书</Button>
                <ShelfViews grid={grid} onChange={setGrid} />
            </div>
            <ShelfResults key={JSON.stringify([selectdata, query])} grid={grid} books={collectdata} borrowed={personal.borrowed}
                actions={renderActions} />
            </div>
        </>
    );
}

const selectoptions = [
    {
        value: 'name',
        label: '图书名称',
    },
    {
        value: 'author',
        label: '图书作者',
    },
    {
        value: 'isbn',
        label: 'ISBN',
    },
    {
        value: 'type',
        label: '图书类别',
    },
    {
        value: 'publish',
        label: '图书出版社',
    },
]

export default CollectList;
