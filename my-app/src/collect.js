import { Button, Table, Input, Space, message, Select } from 'antd'
import React, { useState, useEffect } from 'react';
import { memberApi as axios } from './api/session'

import XLSX from 'xlsx'
import { useOutletContext } from 'react-router-dom';
import useBookStock from './hooks/useBookStock';
import ShelfStats from './shelf/ShelfStats';
import ShelfHeader from './shelf/ShelfHeader';

const { Search } = Input;

const collectColumns = [
    {
        title: '序号',
        dataIndex: 'id',
        key: 'id',
    },
    {
        title: '图书名称',
        dataIndex: 'name',
        key: 'name',
    },
    {
        title: '图书作者',
        dataIndex: 'author',
        key: 'author',
    },
    {
        title: '出版社',
        dataIndex: 'publish',
        key: 'publish',
    },
    {
        title: 'ISBN',
        dataIndex: 'isbn',
        key: 'isbn',
    },
    {
        title: '价格',
        dataIndex: 'price',
        key: 'price',
        render: (price) => <p>{price}元</p>
    },
    {
        title: '出版日期',
        dataIndex: 'pubdate',
        key: 'pubdate',
    },
    {
        title: '操作',
        key: 'action',
        render: (_, record) => (
            <Space size="middle">
                <CancelCollect data={record}/>
            </Space>
        )
    },
]

// 通用post函数
const uniPost = async (url, res) => {
    const response = await axios.post(url, res)
    // console.log('response.data:',response.data)
    return response.data
}

const CancelCollect = (props)=>{
    const data = props.data

    const [isCollect, setCollect] = useState(true)
    const [messageApi, contextHolder] = message.useMessage();
    const info = async() => {
        const self = window.localStorage.getItem('loggedUser')
        const newValue = {
            username: self,
            isbn: data.isbn,
            isCollect:isCollect
        }
        const res1 = await uniPost('http://127.0.0.1:5000/tocollect', newValue)
        messageApi.info(isCollect ? '取消成功！' : '收藏成功！');
        setCollect(!isCollect)
        setTimeout(() => { window.location.reload() }, 2000)
    };

    return (
        <>
            {contextHolder}
            <Button type="primary" onClick={info} >
                {isCollect ?'取消收藏':'收藏'}
            </Button>
        </>
    );
}

const CollectList = ()=>{
    const [collectdata ,setcollectdata] = useState([])

    const [savedata,setsavedata] = useState([])
    const [messageApi, contextHolder] = message.useMessage();

    const [selectdata, setSelectData] = useState('name')
    
    const { collections } = useOutletContext();
    const books = useBookStock(collections.items);
    useEffect(() => {
        setcollectdata(books || []);
        setsavedata(books || []);
    }, [books]);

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

    const onSearch = (value) => {
        // console.log(value);
        
        if(value){
            const filterdata = collectdata.filter(item => {
                // console.log(item.value)
                return item.name.includes(value)
            })
            // console.log(filterdata)
            setcollectdata(filterdata)
        }else{
            setcollectdata(savedata)
        }
    }
    const handleChange = (e) => {
        const values = e.target.value
        // console.log(values)
        if (values) {
            // 这里保存一个原始数据，便于反复查找使用
            const filterdata = savedata.filter(item => {
                // console.log(item.value)
                // 根据不同选择查找数据
                if (selectdata == 'name') {
                    return item.name.includes(values)
                } else if (selectdata == 'author') {
                    return item.author.includes(values)
                } else if (selectdata == 'isbn') {
                    return item.isbn.includes(values)
                } else if (selectdata == 'type') {
                    return item.type.includes(values)
                } else if (selectdata == 'publisher') {
                    return item.publish.includes(values)
                }
            })
            // console.log(filterdata)
            setcollectdata(filterdata)
        } else {
            setcollectdata(savedata)
        }
    }

    const handleSelectChange = (value) => {
        setSelectData(value)
    }

    return (
        <>
            {contextHolder}
            <ShelfHeader />
            <div className="library-width shelf">
            <ShelfStats books={books} />
            <Select defaultValue="图书名称" style={{ width: 120, }} options={selectoptions} className='bookselector'
                value={selectdata} onChange={handleSelectChange} />
            <Search placeholder="请输入..." onSearch={onSearch} onChange={handleChange} enterButton style={{ width: 200, }} />
            <Button type="primary" className="exportBook" ghost onClick={handleexport}>导出图书</Button>
            <Table columns={collectColumns} dataSource={collectdata} locale={{ emptyText: '暂无数据' }} />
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
        value: 'publisher',
        label: '图书出版社',
    },
]

export default CollectList;
