; OA copy and SynchronousClone also copy custom identity properties.
; Recover root object metadata during an explicit paired refresh only.

procedure(lcCloneEligible(o)
  member(o~>objType list("inst" "rect" "path" "pathSeg" "polygon" "stdVia")) &&
    !o~>colayoutStructureUid && !o~>pin && !o~>parent && !o~>children &&
    !o~>route && !ltMppRod(o))

procedure(lcCloneFlatGroup(g)
  g~>type=="syncClone" && !g~>parent && !g~>figGroup && !g~>children &&
    !g~>groupMembers && !g~>textDisplays && !g~>assocTextDisplays)

procedure(lcCloneSource(cv)
  let((ref)
    ref=lcConnRef(cv)
    when(ref && car(ref)=="CELLVIEW" list(nth(1 ref) nth(2 ref) nth(3 ref)))))

procedure(lcCloneUidEvidence(lib cell)
  let((cv objects counts groupCounts duplicate rows groups paths)
    cv=lbView(lib cell)
    objects=ltObjects(cv)
    counts=makeTable('lcCloneCounts 0)
    groupCounts=makeTable('lcCloneGroupCounts 0)
    foreach(o objects
      when(o~>colayoutObjectId counts[o~>colayoutObjectId]=counts[o~>colayoutObjectId]+1))
    foreach(g cv~>figGroups
      when(g~>colayoutReferenceId groupCounts[g~>colayoutReferenceId]=groupCounts[g~>colayoutReferenceId]+1))
    duplicate=setof(o objects o~>colayoutObjectId && counts[o~>colayoutObjectId]>1)
    when(duplicate || exists(g cv~>figGroups g~>colayoutReferenceId && groupCounts[g~>colayoutReferenceId]>1)
      rows=foreach(mapcar o duplicate
        paths=when(o~>objType=="inst" lcNativePaths(o))
        list(o~>colayoutObjectId lbObject(o cv~>DBUPerUU) lbId(o~>figGroup) paths
             if(lcCloneEligible(o) then t else nil) when(paths sprintf(nil "%L" paths))))
      groups=foreach(mapcar g cv~>figGroups
        list(lbId(g) g~>colayoutReferenceId g~>type
          foreach(mapcar f g~>figs list(lbId(f) f~>colayoutObjectId))
          if(lcCloneFlatGroup(g) then t else nil)))
      list(sprintf(nil "%L" cv~>modifiedCounter) cv~>modifiedButNotSaved lcCloneSource(cv) rows groups))))

procedure(lcWriteCloneUidEvidence(lib cell token)
  let((data path port)
    unless(rexMatchp("^[a-zA-Z0-9_-]+$" token) error("INVALID_FILE_TOKEN"))
    data=lcCloneUidEvidence(lib cell)
    when(data
      path=strcat(lbRoot "/.colayout-bridge/clone-ids-" token ".sexpr")
      port=outfile(path) unless(port error("EXPORT_FILE_FAILED"))
      fprintf(port "%L\n" data) close(port) list(path))))

procedure(lcCloneObjectGeometry(o cv)
  let((row)
    row=lbObject(o cv~>DBUPerUU)
    ; Exclude the only property this operation can change.
    list(nth(1 row) nth(2 row) nth(3 row) nth(4 row) nth(6 row)
      sort(setof(p nth(5 row) car(p)!="colayoutObjectId") lambda((a b) alphalessp(car(a) car(b))))
      lbId(o~>figGroup))))

procedure(lcCloneGroupGeometry(g)
  list(g~>name g~>type g~>origin g~>orient g~>ordered
    foreach(mapcar f g~>figs lbId(f))
    sort(setof(p lbProps(g) car(p)!="colayoutReferenceId") lambda((a b) alphalessp(car(a) car(b))))))

procedure(lcRepairCloneUids(lib cell counter reference bindings plan)
  let((cv objects groups objectCounts groupCounts changed newObjects newGroups o uid prop
       before beforeGroups result restored)
    cv=ltWritable(lib cell)
    unless(!cv~>modifiedButNotSaved && counter==sprintf(nil "%L" cv~>modifiedCounter)
      error("CLONE_SOURCE_CHANGED"))
    unless(equal(reference lcCloneSource(cv)) error("CLONE_SOURCE_REFERENCE_CHANGED"))
    objects=ltObjects(cv) groups=cv~>figGroups
    foreach(row bindings
      o=lbObjects[car(row)]
      unless(member(o objects) && o~>objType=="inst" &&
             cadr(row)==sprintf(nil "%L" lcNativePaths(o))
        error("CLONE_BINDING_CHANGED")))
    objectCounts=makeTable('lcCloneRepairObjectCounts 0)
    groupCounts=makeTable('lcCloneRepairGroupCounts 0)
    foreach(o objects when(o~>colayoutObjectId objectCounts[o~>colayoutObjectId]=objectCounts[o~>colayoutObjectId]+1))
    foreach(g groups when(g~>colayoutReferenceId groupCounts[g~>colayoutReferenceId]=groupCounts[g~>colayoutReferenceId]+1))
    changed=makeTable('lcCloneRepairChanged nil)
    foreach(row plan
      o=lbObjects[car(row)] prop=cadr(row)
      unless(o && !changed[o] && stringp(nth(3 row)) && nth(2 row)!=nth(3 row)
        error("CLONE_INVALID_REPAIR_PLAN"))
      cond(
        (prop=="colayoutObjectId"
          unless(member(o objects) && lcCloneEligible(o) &&
                 o~>colayoutObjectId==nth(2 row) && objectCounts[nth(2 row)]>1
            error("CLONE_OBJECT_CHANGED"))
          before=cons(list(o lcCloneObjectGeometry(o cv)) before))
        (prop=="colayoutReferenceId"
          unless(member(o groups) && lcCloneFlatGroup(o) &&
                 o~>colayoutReferenceId==nth(2 row) && groupCounts[nth(2 row)]>1
            error("CLONE_GROUP_CHANGED")))
        (t error("CLONE_INVALID_ID_PROPERTY")))
      changed[o]=row)
    newObjects=makeTable('lcCloneNewObjectIds nil)
    newGroups=makeTable('lcCloneNewGroupIds nil)
    foreach(o objects
      uid=if(changed[o] then nth(3 changed[o]) else o~>colayoutObjectId)
      when(uid when(newObjects[uid] error("CLONE_RESULT_DUPLICATE_UID")) newObjects[uid]=t))
    foreach(g groups
      uid=if(changed[g] then nth(3 changed[g]) else g~>colayoutReferenceId)
      when(uid when(newGroups[uid] error("CLONE_RESULT_DUPLICATE_GROUP_UID")) newGroups[uid]=t))
    beforeGroups=foreach(mapcar g groups list(g lcCloneGroupGeometry(g)))
    unless(cv~>mode=="a" || dbReopen(cv "a") error("CLONE_REOPEN_FAILED"))
    result=errset(progn(
      foreach(row plan
        unless(dbReplaceProp(lbObjects[car(row)] cadr(row) "string" nth(3 row))
          error("CLONE_SET_ID_FAILED")))
      ltIndex(cv)
      foreach(row before
        unless(equal(cadr(row) lcCloneObjectGeometry(car(row) cv))
          error("CLONE_GEOMETRY_CHANGED")))
      foreach(row beforeGroups
        unless(equal(cadr(row) lcCloneGroupGeometry(car(row)))
          error("CLONE_GROUP_MEMBERSHIP_CHANGED")))
      unless(dbSave(cv) error("CLONE_SAVE_FAILED")) t) t)
    unless(result
      restored=errset(progn(
        foreach(row plan
          unless(dbReplaceProp(lbObjects[car(row)] cadr(row) "string" nth(2 row))
            error("CLONE_RESTORE_ID_FAILED")))
        unless(dbSave(cv) error("CLONE_RESTORE_SAVE_FAILED")) t) t)
      if(restored then error("CLONE_REPAIR_ROLLED_BACK") else error("CLONE_REPAIR_RECOVERY_REQUIRED")))
    length(plan)))

procedure(lcRunCloneUidRepair(lib cell token)
  let((request)
    request=ltRequests[token]
    unless(request error("REQUEST_PAYLOAD_MISSING"))
    unwindProtect(lcRepairCloneUids(lib cell car(request) cadr(request) nth(2 request) nth(3 request))
      ltRequests[token]=nil)))
