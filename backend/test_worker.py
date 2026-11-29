from unittest.mock import patch, MagicMock
import worker

def schedule(**changes):
    return {"id":"job","user_id":"owner","attempts":0,"video_id":"video","channel_id":"channel","title":"Old title","visibility":"public","made_for_kids":False,**changes}

def test_claim_lost_never_uploads():
    with patch("worker.db",return_value=[]),patch("worker.owned") as owned:
        worker.process(schedule())
        owned.assert_not_called()

def test_claimed_metadata_controls_upload():
    current=schedule(title="Edited title",visibility="private",channel_id="new-channel")
    yt=MagicMock()
    yt.videos.return_value.insert.return_value.next_chunk.return_value=(None,{"id":"video123"})
    with patch("worker.db",return_value=[current]),patch("worker.owned",side_effect=[{"is_active":True},{"object_key":"video.mp4"}]) as owned,patch("worker.refresh_access",return_value="token"),patch("worker.build",return_value=yt),patch("worker.storage"),patch("worker.settings",return_value={"R2_BUCKET":"test"}),patch("worker.MediaFileUpload"),patch("worker.patch") as update,patch("worker.log"):
        worker.process(schedule())
        body=yt.videos.return_value.insert.call_args.kwargs["body"]
        assert body["snippet"]["title"]=="Edited title"
        assert body["status"]["privacyStatus"]=="private"
        assert owned.call_args_list[0].args[-1]=="new-channel"
        assert update.call_args.args[1]["status"]=="processing"

def test_activity_failure_is_nonfatal():
    with patch("worker.db",side_effect=RuntimeError("unavailable")):
        worker.log(schedule(),"uploaded","test")

def test_processing_visibility_mismatch():
    post=schedule(youtube_video_id="abc",visibility="public")
    yt=MagicMock()
    yt.videos.return_value.list.return_value.execute.return_value={"items":[{"status":{"uploadStatus":"processed","privacyStatus":"private"}}]}
    with patch("worker.owned"),patch("worker.refresh_access",return_value="token"),patch("worker.build",return_value=yt),patch("worker.patch") as update:
        worker.reconcile(post)
        assert update.call_args.args[1]["status"]=="needs_review"

def test_processing_success_records_completion():
    post=schedule(youtube_video_id="abc",visibility="private")
    yt=MagicMock()
    yt.videos.return_value.list.return_value.execute.return_value={"items":[{"status":{"uploadStatus":"processed","privacyStatus":"private"}}]}
    with patch("worker.owned"),patch("worker.refresh_access",return_value="token"),patch("worker.build",return_value=yt),patch("worker.patch") as update,patch("worker.log") as log:
        worker.reconcile(post)
        assert update.call_args.args[1]["status"]=="published"
        assert log.call_args.args[1]=="published"

def test_known_video_id_survives_failed_status_write():
    yt=MagicMock()
    yt.videos.return_value.insert.return_value.next_chunk.return_value=(None,{"id":"video123"})
    with patch("worker.db",return_value=[schedule()]),patch("worker.owned",side_effect=[{"is_active":True},{"object_key":"video.mp4"}]),patch("worker.refresh_access",return_value="token"),patch("worker.build",return_value=yt),patch("worker.storage"),patch("worker.settings",return_value={"R2_BUCKET":"test"}),patch("worker.MediaFileUpload"),patch("worker.patch",side_effect=[RuntimeError("db"),[]]) as update,patch("worker.log"):
        worker.process(schedule())
        assert update.call_args.args[1]["youtube_video_id"]=="video123"
        assert update.call_args.args[1]["status"]=="needs_review"
