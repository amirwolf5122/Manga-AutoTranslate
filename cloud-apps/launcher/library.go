package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

// One local profile per installation. GitHub only starts the web session.
type settings map[string]string

func readSettings(file string) (settings, error) {
	data := settings{}
	raw, err := os.ReadFile(file)
	if os.IsNotExist(err) {
		return data, nil
	}
	if err != nil {
		return nil, err
	}
	if err = json.Unmarshal(raw, &data); err != nil || data == nil {
		return nil, os.ErrInvalid
	}
	return data, nil
}
func storeSettings(file string, data settings) error {
	raw, err := json.Marshal(data)
	if err != nil {
		return err
	}
	return writePrivate(file, raw)
}

// Merge the old per-login libraries once, newest settings first. Leave
// the previous files intact as a backup. Never reimport after a deletion.
func (c *controller) readProfile() (settings, error) {
	path := filepath.Join(c.base, "profile.json")
	if _, err := os.Stat(path); !os.IsNotExist(err) {
		return readSettings(path)
	}
	entries, err := os.ReadDir(c.base)
	if err != nil {
		return nil, err
	}
	var old []os.FileInfo
	for _, e := range entries {
		if strings.HasPrefix(e.Name(), "data-") && strings.HasSuffix(e.Name(), ".json") {
			info, err := e.Info()
			if err != nil {
				return nil, err
			}
			if info.Mode().IsRegular() {
				old = append(old, info)
			}
		}
	}
	sort.SliceStable(old, func(i, j int) bool { return old[i].ModTime().After(old[j].ModTime()) })
	out := settings{}
	for _, f := range old {
		data, err := readSettings(filepath.Join(c.base, f.Name()))
		if err != nil {
			return nil, err
		}
		for _, k := range savedKeys {
			value, ok := data[k]
			if !ok {
				continue
			}
			current, exists := out[k]
			if !exists {
				out[k] = value
				continue
			}
			switch k {
			case "mtV2Library", "mtV2History", "mtPinnedSources":
				var items, more []any
				if json.Unmarshal([]byte(current), &items) != nil || json.Unmarshal([]byte(value), &more) != nil {
					continue
				}
				seen := map[string]bool{}
				var combined []any
				for _, item := range append(items, more...) {
					id := item
					if obj, ok := item.(map[string]any); ok {
						if obj["k"] != nil {
							id = obj["k"]
						} else if card, ok := obj["c"].(map[string]any); ok {
							id = []any{obj["src"], card["id"]}
						}
					}
					key, _ := json.Marshal(id)
					if !seen[string(key)] {
						combined = append(combined, item)
						seen[string(key)] = true
					}
				}
				if len(combined) > 0 {
					raw, _ := json.Marshal(combined)
					out[k] = string(raw)
				}
			case "mtV2Read", "mtPinnedMeta":
				var first, other map[string]any
				if json.Unmarshal([]byte(current), &first) != nil || json.Unmarshal([]byte(value), &other) != nil || other == nil {
					continue
				}
				for id, v := range first {
					other[id] = v
				}
				raw, _ := json.Marshal(other)
				out[k] = string(raw)
			}
		}
	}
	if len(old) > 0 {
		return out, storeSettings(path, sanitize(out))
	}
	return out, nil
}

func (c *controller) profile(save bool, input settings, removed []string) (settings, error) {
	c.storage.Lock()
	defer c.storage.Unlock()
	data, err := c.readProfile()
	if err != nil {
		return nil, err
	}
	data = sanitize(data)
	if !save {
		return data, nil
	}
	for key, value := range sanitize(input) {
		data[key] = value
	}
	for _, key := range removed {
		delete(data, key)
	}
	raw, err := json.Marshal(data)
	if err != nil || len(raw) > 8<<20 {
		return nil, os.ErrInvalid
	}
	return nil, writePrivate(filepath.Join(c.base, "profile.json"), raw)
}
