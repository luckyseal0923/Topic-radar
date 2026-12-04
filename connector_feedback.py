"""Authenticated polling adapter; not enabled until the connector contract is deployed."""
import re,requests
from storage_lock import begin_review_write
from social_flex_feedback import apply_verified_event

API_ORIGIN='https://linebot-next.wfhai.org'

def poll_gateway_feedback(connection, credential, destination_hash, *, http=requests):
    if not isinstance(credential,str) or not re.fullmatch(r'fbk_[A-Za-z0-9_-]{43}',credential):
        return {'applied':0,'acknowledged':0,'error':'尚未設定有效的回報讀取憑證'}
    headers={'Authorization':'Bearer '+credential}
    try:
        response=http.get(API_ORIGIN+'/api/v1/feedback',headers=headers,timeout=10,allow_redirects=False)
        if response.status_code!=200:return {'applied':0,'acknowledged':0,'error':'接線站回報讀取失敗（HTTP '+str(response.status_code)+'）'}
        data=response.json()
        if not isinstance(data,dict) or not isinstance(data.get('events'),list) or len(data['events'])>100: raise ValueError('invalid response')
    except (requests.RequestException,ValueError,TypeError):
        return {'applied':0,'acknowledged':0,'error':'接線站回報連線或格式錯誤'}
    applied=0;acked=0;unmatched=0;ack_failed=0
    for event in data['events']:
        try:
            try:
                begin_review_write(connection)
                result=apply_verified_event(connection,destination_hash,event)
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if result not in ('applied','stale','duplicate'):
                unmatched+=1;continue
            if result=='applied':applied+=1
            event_id=event['id']
            ack=http.post(API_ORIGIN+'/api/v1/feedback/'+event_id+'/ack',headers=headers,timeout=10,allow_redirects=False)
            if ack.status_code==200 and ack.json().get('acknowledged') is True:acked+=1
            else:ack_failed+=1
        except (requests.RequestException,ValueError,KeyError,TypeError): ack_failed+=1
    return {'applied':applied,'acknowledged':acked,'unmatched':unmatched,'ack_failed':ack_failed}
